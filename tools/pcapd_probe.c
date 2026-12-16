/*
 * pcapd_probe.c - ask one question at the bench and prove the answer: does this phone start
 * com.apple.pcapd over usbmux, and does it then send packets we can read?
 *
 * Why this exists: the app does not speak usbmux or lockdown itself. Every device read is a
 * libimobiledevice command-line tool started as a child process, and none of those tools
 * captures packets (tools/Makefile.am at a7c6a134 has no pcapd program). Before a capture
 * panel is worth building, one fact has to come off a real phone: whether Apple's pcapd
 * service answers on this iOS without a developer image, and what it says when it does not.
 * This probe answers that and nothing else. It is not part of the app and it changes
 * nothing on the phone. It writes one file: its own transcript, pcapd_probe.txt in the
 * folder the window is in, so the answer can be sent to someone instead of retyped from a
 * console window.
 *
 * The steps are printed in order and the one that fails says so:
 *   1. a device on usbmux (no device / not paired / paired but locked are three answers)
 *   2. the lockdown handshake, and which phone answered
 *   3. com.apple.pcapd started, with the port it was given
 *   4. packets actually read, each printed with the pid and process name from its header
 *   VERDICT: one line, service started yes/no, packets received yes/no, and the exact error
 *
 * Exit codes:
 *   0  handshake, service and packets all worked
 *   2  no device on usbmux
 *   3  the phone is not paired with this computer (no record, invalid record, or trust refused)
 *   4  the phone is paired and locked: unlock it and run again
 *   5  the trust dialog was still waiting for an answer on the phone
 *   6  lockdown handshake failed for another reason
 *   7  the service did not start
 *   8  the service started and no packet arrived in the window
 *   9  bad usage
 *
 * Built against the same pinned libimobiledevice the engine builds (a7c6a134), the same way
 * tools/iboot_console.c is built against libirecovery: one small program, linked to the
 * library, started as a child process, no library inside the app.
 */

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include <libimobiledevice/libimobiledevice.h>
#include <libimobiledevice/lockdown.h>
#include <libimobiledevice/property_list_service.h>
#include <libimobiledevice/service.h>
#include <plist/plist.h>

#include "pcapd_packet.h"

#define PCAPD_SERVICE "com.apple.pcapd"
/* iOS 17 and later can expose the same capture through the CoreDevice tunnel under this
   name. It is not the route this probe takes; when the legacy name is refused the probe
   tries this one once, so the report can say which of the two the phone knows. */
#define PCAPD_SERVICE_TUNNEL "com.apple.pcapd.shim.remote"

/* The transcript beside the console: the same lines, so the bench answer travels as a file
   rather than as a retyped window. It is opened once, in main, before anything is said. */
#define TRANSCRIPT_NAME "pcapd_probe.txt"
static FILE* transcript = NULL;

static void say(const char* fmt, ...)
{
	va_list ap;
	va_start(ap, fmt);
	vfprintf(stdout, fmt, ap);
	va_end(ap);
	fputc('\n', stdout);
	fflush(stdout);
	if (transcript != NULL) {
		va_start(ap, fmt);
		vfprintf(transcript, fmt, ap);
		va_end(ap);
		fputc('\n', transcript);
		fflush(transcript);
	}
}

static void close_transcript(void)
{
	if (transcript != NULL) {
		fclose(transcript);
		transcript = NULL;
	}
}

static void hexdump(const char* label, const unsigned char* b, size_t n)
{
	size_t i;
	char line[256];
	size_t used = 0;
	used += (size_t)snprintf(line + used, sizeof line - used, "%s:", label);
	for (i = 0; i < n && used + 4 < sizeof line; i++) {
		used += (size_t)snprintf(line + used, sizeof line - used, " %02x", b[i]);
	}
	say("%s", line);
}

/* The enum name, so the report can quote what the library called the failure rather than
   only a number a reader has to look up. */
static const char* lockdown_name(lockdownd_error_t err)
{
	switch (err) {
	case LOCKDOWN_E_SUCCESS: return "LOCKDOWN_E_SUCCESS";
	case LOCKDOWN_E_INVALID_ARG: return "LOCKDOWN_E_INVALID_ARG";
	case LOCKDOWN_E_INVALID_CONF: return "LOCKDOWN_E_INVALID_CONF";
	case LOCKDOWN_E_PLIST_ERROR: return "LOCKDOWN_E_PLIST_ERROR";
	case LOCKDOWN_E_PAIRING_FAILED: return "LOCKDOWN_E_PAIRING_FAILED";
	case LOCKDOWN_E_SSL_ERROR: return "LOCKDOWN_E_SSL_ERROR";
	case LOCKDOWN_E_DICT_ERROR: return "LOCKDOWN_E_DICT_ERROR";
	case LOCKDOWN_E_RECEIVE_TIMEOUT: return "LOCKDOWN_E_RECEIVE_TIMEOUT";
	case LOCKDOWN_E_MUX_ERROR: return "LOCKDOWN_E_MUX_ERROR";
	case LOCKDOWN_E_NO_RUNNING_SESSION: return "LOCKDOWN_E_NO_RUNNING_SESSION";
	case LOCKDOWN_E_INVALID_RESPONSE: return "LOCKDOWN_E_INVALID_RESPONSE";
	case LOCKDOWN_E_MISSING_KEY: return "LOCKDOWN_E_MISSING_KEY";
	case LOCKDOWN_E_MISSING_VALUE: return "LOCKDOWN_E_MISSING_VALUE";
	case LOCKDOWN_E_GET_PROHIBITED: return "LOCKDOWN_E_GET_PROHIBITED";
	case LOCKDOWN_E_SET_PROHIBITED: return "LOCKDOWN_E_SET_PROHIBITED";
	case LOCKDOWN_E_REMOVE_PROHIBITED: return "LOCKDOWN_E_REMOVE_PROHIBITED";
	case LOCKDOWN_E_IMMUTABLE_VALUE: return "LOCKDOWN_E_IMMUTABLE_VALUE";
	case LOCKDOWN_E_PASSWORD_PROTECTED: return "LOCKDOWN_E_PASSWORD_PROTECTED";
	case LOCKDOWN_E_USER_DENIED_PAIRING: return "LOCKDOWN_E_USER_DENIED_PAIRING";
	case LOCKDOWN_E_PAIRING_DIALOG_RESPONSE_PENDING: return "LOCKDOWN_E_PAIRING_DIALOG_RESPONSE_PENDING";
	case LOCKDOWN_E_MISSING_HOST_ID: return "LOCKDOWN_E_MISSING_HOST_ID";
	case LOCKDOWN_E_INVALID_HOST_ID: return "LOCKDOWN_E_INVALID_HOST_ID";
	case LOCKDOWN_E_SESSION_ACTIVE: return "LOCKDOWN_E_SESSION_ACTIVE";
	case LOCKDOWN_E_SESSION_INACTIVE: return "LOCKDOWN_E_SESSION_INACTIVE";
	case LOCKDOWN_E_MISSING_SESSION_ID: return "LOCKDOWN_E_MISSING_SESSION_ID";
	case LOCKDOWN_E_INVALID_SESSION_ID: return "LOCKDOWN_E_INVALID_SESSION_ID";
	case LOCKDOWN_E_MISSING_SERVICE: return "LOCKDOWN_E_MISSING_SERVICE";
	case LOCKDOWN_E_INVALID_SERVICE: return "LOCKDOWN_E_INVALID_SERVICE";
	case LOCKDOWN_E_SERVICE_LIMIT: return "LOCKDOWN_E_SERVICE_LIMIT";
	case LOCKDOWN_E_MISSING_PAIR_RECORD: return "LOCKDOWN_E_MISSING_PAIR_RECORD";
	case LOCKDOWN_E_SAVE_PAIR_RECORD_FAILED: return "LOCKDOWN_E_SAVE_PAIR_RECORD_FAILED";
	case LOCKDOWN_E_INVALID_PAIR_RECORD: return "LOCKDOWN_E_INVALID_PAIR_RECORD";
	case LOCKDOWN_E_SERVICE_PROHIBITED: return "LOCKDOWN_E_SERVICE_PROHIBITED";
	case LOCKDOWN_E_ESCROW_LOCKED: return "LOCKDOWN_E_ESCROW_LOCKED";
	case LOCKDOWN_E_PAIRING_PROHIBITED_OVER_THIS_CONNECTION: return "LOCKDOWN_E_PAIRING_PROHIBITED_OVER_THIS_CONNECTION";
	case LOCKDOWN_E_FMIP_PROTECTED: return "LOCKDOWN_E_FMIP_PROTECTED";
	case LOCKDOWN_E_MC_PROTECTED: return "LOCKDOWN_E_MC_PROTECTED";
	case LOCKDOWN_E_MC_CHALLENGE_REQUIRED: return "LOCKDOWN_E_MC_CHALLENGE_REQUIRED";
	default: return "LOCKDOWN_E_UNKNOWN_ERROR";
	}
}

static const char* node_type_name(plist_type t)
{
	switch (t) {
	case PLIST_DATA: return "data";
	case PLIST_DICT: return "dict";
	case PLIST_ARRAY: return "array";
	case PLIST_STRING: return "string";
	case PLIST_NONE: return "none";
	default: return "other";
	}
}

static void read_string(lockdownd_client_t client, const char* key, char* out, size_t out_size)
{
	plist_t v = NULL;
	out[0] = '\0';
	if (lockdownd_get_value(client, NULL, key, &v) == LOCKDOWN_E_SUCCESS && v != NULL) {
		char* s = NULL;
		plist_get_string_val(v, &s);
		if (s != NULL) {
			snprintf(out, out_size, "%s", s);
			free(s);
		}
		plist_free(v);
	}
}

static void usage(void)
{
	say("usage: pcapd_probe.exe [-u <udid>] [-s <seconds>] [-n <packets>]");
	say("  asks whether this phone starts com.apple.pcapd over usbmux and sends packets");
	say("  -u  the phone to use, when more than one is on USB");
	say("  -s  how long to listen for packets, in seconds (default 5)");
	say("  -n  how many packets to print in full (default 8)");
}

int main(int argc, char** argv)
{
	const char* want_udid = NULL;
	int seconds = 5;
	int print_limit = 8;
	int i;

	char** devices = NULL;
	int device_count = 0;
	idevice_t device = NULL;
	lockdownd_client_t lockdown = NULL;
	lockdownd_service_descriptor_t descriptor = NULL;
	property_list_service_client_t plist_client = NULL;

	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "-u") && i + 1 < argc) {
			want_udid = argv[++i];
		} else if (!strcmp(argv[i], "-s") && i + 1 < argc) {
			seconds = atoi(argv[++i]);
		} else if (!strcmp(argv[i], "-n") && i + 1 < argc) {
			print_limit = atoi(argv[++i]);
		} else if (!strcmp(argv[i], "-h") || !strcmp(argv[i], "--help")) {
			usage();
			return 9;
		} else {
			usage();
			return 9;
		}
	}
	if (seconds < 1) {
		seconds = 1;
	}
	if (seconds > 60) {
		seconds = 60;
	}
	if (print_limit < 1) {
		print_limit = 1;
	}

	transcript = fopen(TRANSCRIPT_NAME, "w");
	if (transcript == NULL) {
		say("note: %s could not be opened here, so only this window has the answer", TRANSCRIPT_NAME);
	} else {
		atexit(close_transcript);
	}
	say("pcapd_probe: asking %s over usbmux", PCAPD_SERVICE);
	say("time: %ld", (long)time(NULL));
	say("transcript: %s", transcript != NULL ? TRANSCRIPT_NAME : "(not written)");

	/* Step 1: is there a device at all. A phone that is not on usbmux is a different
	   answer from one that is there and refuses, and the two need different sentences. */
	idevice_error_t derr = idevice_get_device_list(&devices, &device_count);
	if (derr != IDEVICE_E_SUCCESS) {
		say("STEP 1 device: FAILED code=%d text=%s", (int)derr, idevice_strerror(derr));
		say("MEANING: usbmux could not be asked for a device list. Is the Apple Mobile Device service running?");
		say("VERDICT: service_started=no packets_received=no error=\"idevice_get_device_list: %s (%d)\"",
		    idevice_strerror(derr), (int)derr);
		return 2;
	}
	if (device_count == 0) {
		say("STEP 1 device: none. usbmux answered with an empty list.");
		say("MEANING: no phone is visible on USB. Plug it in, unlock it, and run again.");
		say("VERDICT: service_started=no packets_received=no error=\"no device on usbmux\"");
		idevice_device_list_free(devices);
		return 2;
	}
	say("STEP 1 device: %d on usbmux", device_count);
	for (i = 0; i < device_count; i++) {
		say("  device[%d]: %s", i, devices[i]);
	}
	if (want_udid == NULL && device_count > 1) {
		say("STEP 1 device: FAILED more than one phone is on USB and no -u was given");
		say("MEANING: run again with -u and one of the UDIDs above, so the report names the phone it read.");
		say("VERDICT: service_started=no packets_received=no error=\"more than one device; pass -u <udid>\"");
		idevice_device_list_free(devices);
		return 2;
	}
	{
		const char* use = want_udid ? want_udid : devices[0];
		derr = idevice_new(&device, use);
		idevice_device_list_free(devices);
		if (derr != IDEVICE_E_SUCCESS || device == NULL) {
			say("STEP 1 device: FAILED opening %s code=%d text=%s", use, (int)derr, idevice_strerror(derr));
			say("VERDICT: service_started=no packets_received=no error=\"idevice_new: %s (%d)\"",
			    idevice_strerror(derr), (int)derr);
			return 2;
		}
		say("STEP 1 device: opened %s", use);
	}

	/* Step 2: the lockdown handshake. This is where "not paired" and "paired but locked"
	   separate, and they are the two answers a technician acts on differently. */
	{
		lockdownd_error_t lerr = lockdownd_client_new_with_handshake(device, &lockdown, "pcapd_probe");
		if (lerr != LOCKDOWN_E_SUCCESS || lockdown == NULL) {
			say("STEP 2 lockdown: FAILED code=%d name=%s text=%s",
			    (int)lerr, lockdown_name(lerr), lockdownd_strerror(lerr));
			switch (lerr) {
			case LOCKDOWN_E_PASSWORD_PROTECTED:
				say("MEANING: the phone is paired with this computer and is locked. Unlock it and run again.");
				say("VERDICT: service_started=no packets_received=no error=\"%s (%d)\"",
				    lockdownd_strerror(lerr), (int)lerr);
				idevice_free(device);
				return 4;
			case LOCKDOWN_E_INVALID_HOST_ID:
			case LOCKDOWN_E_MISSING_HOST_ID:
			case LOCKDOWN_E_MISSING_PAIR_RECORD:
			case LOCKDOWN_E_INVALID_PAIR_RECORD:
			case LOCKDOWN_E_PAIRING_FAILED:
			case LOCKDOWN_E_USER_DENIED_PAIRING:
				say("MEANING: this phone is not paired with this computer, or the pairing was refused on the phone. Unlock it, plug it in, tap Trust, and run again.");
				say("VERDICT: service_started=no packets_received=no error=\"%s (%d)\"",
				    lockdownd_strerror(lerr), (int)lerr);
				idevice_free(device);
				return 3;
			case LOCKDOWN_E_PAIRING_DIALOG_RESPONSE_PENDING:
				say("MEANING: the phone is showing the Trust dialog. Tap Trust on the phone, then run again.");
				say("VERDICT: service_started=no packets_received=no error=\"%s (%d)\"",
				    lockdownd_strerror(lerr), (int)lerr);
				idevice_free(device);
				return 5;
			default:
				say("MEANING: the handshake failed before any service was asked for. The line above is the library's own text.");
				say("VERDICT: service_started=no packets_received=no error=\"%s (%d)\"",
				    lockdownd_strerror(lerr), (int)lerr);
				idevice_free(device);
				return 6;
			}
		}
		say("STEP 2 lockdown: OK label=pcapd_probe");
	}
	{
		char product[64], version[64], udid[128];
		read_string(lockdown, "ProductType", product, sizeof product);
		read_string(lockdown, "ProductVersion", version, sizeof version);
		read_string(lockdown, "UniqueDeviceID", udid, sizeof udid);
		say("STEP 2b phone: ProductType=%s ProductVersion=%s UDID=%s",
		    product[0] ? product : "(not reported)", version[0] ? version : "(not reported)",
		    udid[0] ? udid : "(not reported)");
	}

	/* Step 3: the service itself. */
	{
		lockdownd_error_t lerr = lockdownd_start_service(lockdown, PCAPD_SERVICE, &descriptor);
		if (lerr != LOCKDOWN_E_SUCCESS || descriptor == NULL) {
			say("STEP 3 %s: FAILED code=%d name=%s text=%s",
			    PCAPD_SERVICE, (int)lerr, lockdown_name(lerr), lockdownd_strerror(lerr));
			{
				lockdownd_service_descriptor_t alt = NULL;
				lockdownd_error_t aerr = lockdownd_start_service(lockdown, PCAPD_SERVICE_TUNNEL, &alt);
				say("STEP 3b %s: %s code=%d name=%s text=%s", PCAPD_SERVICE_TUNNEL,
				    aerr == LOCKDOWN_E_SUCCESS ? "started" : "FAILED",
				    (int)aerr, lockdown_name(aerr), lockdownd_strerror(aerr));
				if (alt != NULL) {
					lockdownd_service_descriptor_free(alt);
				}
			}
			say("VERDICT: service_started=no packets_received=no error=\"%s: %s (%d)\"",
			    PCAPD_SERVICE, lockdownd_strerror(lerr), (int)lerr);
			lockdownd_client_free(lockdown);
			idevice_free(device);
			return 7;
		}
		say("STEP 3 %s: started port=%u ssl=%d", PCAPD_SERVICE,
		    (unsigned)descriptor->port, descriptor->ssl_enabled ? 1 : 0);
	}

	/* Step 4: read what it sends. A service that starts and sends nothing has not answered
	   the question, so the packets are counted, not assumed. */
	{
		property_list_service_error_t perr =
		    property_list_service_client_new(device, descriptor, &plist_client);
		if (perr != PROPERTY_LIST_SERVICE_E_SUCCESS || plist_client == NULL) {
			say("STEP 4 connection: FAILED code=%d", (int)perr);
			say("VERDICT: service_started=yes packets_received=no error=\"property_list_service_client_new code=%d\"",
			    (int)perr);
			lockdownd_service_descriptor_free(descriptor);
			lockdownd_client_free(lockdown);
			idevice_free(device);
			return 8;
		}
	}
	{
		time_t deadline = time(NULL) + seconds;
		unsigned long packets = 0, printed = 0, timeouts = 0, bad = 0;
		char last_error[256];
		last_error[0] = '\0';

		while (time(NULL) <= deadline) {
			plist_t node = NULL;
			property_list_service_error_t perr =
			    property_list_service_receive_plist_with_timeout(plist_client, &node, 1000);
			if (perr == PROPERTY_LIST_SERVICE_E_RECEIVE_TIMEOUT) {
				timeouts++;
				continue;
			}
			if (perr != PROPERTY_LIST_SERVICE_E_SUCCESS || node == NULL) {
				snprintf(last_error, sizeof last_error, "receive_plist code=%d", (int)perr);
				say("STEP 4 receive: FAILED code=%d after %lu packet(s)", (int)perr, packets);
				break;
			}
			{
				plist_t data = node;
				if (plist_get_node_type(node) == PLIST_DICT) {
					/* Defensive: if the service ever wraps the bytes in a dictionary,
					   say so and use its "data" value rather than failing silently. */
					plist_t inner = plist_dict_get_item(node, "data");
					say("STEP 4 note: packet arrived as a dict, using its \"data\" value");
					if (inner != NULL) {
						data = inner;
					}
				}
				if (plist_get_node_type(data) != PLIST_DATA) {
					snprintf(last_error, sizeof last_error, "packet node is %s, not data",
					         node_type_name(plist_get_node_type(data)));
					say("STEP 4 parse: FAILED %s", last_error);
					bad++;
				} else {
					char* bytes = NULL;
					uint64_t length = 0;
					plist_get_data_val(data, &bytes, &length);
					if (bytes == NULL || length == 0) {
						snprintf(last_error, sizeof last_error, "packet data was empty");
						say("STEP 4 parse: FAILED %s", last_error);
						bad++;
					} else {
						struct pcapd_packet p;
						int rc = pcapd_parse((const unsigned char*)bytes, (size_t)length, &p);
						packets++;
						if (rc != 0) {
							snprintf(last_error, sizeof last_error,
							         "pcapd_parse rc=%d on a %llu-byte payload", rc,
							         (unsigned long long)length);
							say("STEP 4 parse: FAILED %s", last_error);
							hexdump("  first 64 bytes", (const unsigned char*)bytes,
							        length < 64 ? (size_t)length : 64);
							bad++;
						} else {
							if (printed < (unsigned long)print_limit) {
								say("PKT %lu: pid=%u comm=%s if=%s.%u family=%u len=%u hdr=%u v=%u ts=%u.%06u",
								    printed + 1, (unsigned)p.pid, p.comm, p.interface_name,
								    (unsigned)p.unit, (unsigned)p.protocol_family,
								    (unsigned)p.packet_length, (unsigned)p.header_length,
								    (unsigned)p.header_version, (unsigned)p.seconds,
								    (unsigned)p.microseconds);
								if (printed == 0) {
									hexdump("  first 32 header bytes",
									        (const unsigned char*)bytes,
									        length < 32 ? (size_t)length : 32);
									if (p.header_length != PCAPD_FIXED_HEADER) {
										say("  note: header_length is %u, not %u. The field offsets this probe reads are the %u-byte ones; a different header means the layout moved.",
										    (unsigned)p.header_length, (unsigned)PCAPD_FIXED_HEADER,
										    (unsigned)PCAPD_FIXED_HEADER);
									}
									if (p.frame_pre_length == 0) {
										say("  note: frame_pre_length is 0, so this frame carries no link header (a pdp_ip cellular packet looks like this). A pcap writer would have to prepend one.");
									}
								}
								printed++;
							}
						}
					}
					if (bytes != NULL) {
						free(bytes);
					}
				}
			}
			plist_free(node);
		}

		say("STEP 4 packets: %lu read, %lu printed, %lu unparsed, %lu timeout(s) in %d s",
		    packets, printed, bad, timeouts, seconds);
		if (packets == 0) {
			if (last_error[0] == '\0') {
				snprintf(last_error, sizeof last_error,
				         "no packet arrived in %d s (%lu timeouts)", seconds, timeouts);
			}
			say("MEANING: the service started and sent nothing. That is not a yes: a capture panel built on this would show an empty list.");
			say("VERDICT: service_started=yes packets_received=no error=\"%s\"", last_error);
			property_list_service_client_free(plist_client);
			lockdownd_service_descriptor_free(descriptor);
			lockdownd_client_free(lockdown);
			idevice_free(device);
			return 8;
		}
		say("VERDICT: service_started=yes packets_received=yes packets=%lu printed=%lu unparsed=%lu seconds=%d",
		    packets, printed, bad, seconds);
	}

	property_list_service_client_free(plist_client);
	lockdownd_service_descriptor_free(descriptor);
	lockdownd_client_free(lockdown);
	idevice_free(device);
	return 0;
}
