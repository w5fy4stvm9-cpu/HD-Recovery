/*
 * iboot_console.c - send one line to iBoot over USB and print exactly what came back.
 *
 * Why this exists: `irecovery -c "<line>"` sends the line and exits without reading the
 * reply (tools/irecovery.c, the kSendCommand branch), so a panel built on it can never show
 * what the phone said. This tool does the one thing the CLI does not: it opens the session,
 * subscribes to IRECV_RECEIVED, sends the line once, drains for a fixed window, and writes
 * the received bytes to stdout verbatim.
 *
 * What goes to stdout: the phone's bytes, and nothing else. Every status goes to stderr as
 * one "STATUS: ..." line, so a caller can tell "the phone said nothing" from "the call
 * failed" without parsing anything the phone wrote.
 *
 * Exit codes:
 *   0  the line was sent (whether or not the phone answered)
 *   2  the session could not be opened (no device, or not in a mode that answers)
 *   3  the send failed
 *   4  the line was empty or 0x100 bytes or longer, which libirecovery refuses
 *   5  bad usage
 *
 * Built against the same pinned libirecovery the engine builds (d767ca5). The API used is
 * the documented one: irecv_open_with_ecid, irecv_event_subscribe(IRECV_RECEIVED),
 * irecv_send_command_breq with irecv_command_is_breq, irecv_receive, irecv_close.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include <libirecovery.h>

#define MAX_COMMAND 0x100 /* libirecovery refuses a command this long or longer */

static int received_any = 0;

static int received_cb(irecv_client_t client, const irecv_event_t* event)
{
	if (event->type != IRECV_RECEIVED || event->data == NULL || event->size <= 0) {
		return 0;
	}
	/* Verbatim: no trimming, no filtering, no rewriting. */
	fwrite(event->data, 1, (size_t)event->size, stdout);
	fflush(stdout);
	received_any = 1;
	return 0;
}

static double now_ms(void)
{
	struct timespec ts;
	clock_gettime(CLOCK_MONOTONIC, &ts);
	return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1000000.0;
}

static void usage(void)
{
	fprintf(stderr,
	        "usage: iboot_console -c <line> [-t <drain_ms>] [-u <ecid>]\n"
	        "       iboot_console --info\n"
	        "sends one line to iBoot over USB and prints the phone's bytes on stdout\n");
}

int main(int argc, char** argv)
{
	const char* command = NULL;
	const char* ecid_arg = NULL;
	int drain_ms = 700;
	int want_info = 0;
	int i;

	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "-c") && i + 1 < argc) {
			command = argv[++i];
		} else if (!strcmp(argv[i], "-t") && i + 1 < argc) {
			drain_ms = atoi(argv[++i]);
		} else if (!strcmp(argv[i], "-u") && i + 1 < argc) {
			ecid_arg = argv[++i];
		} else if (!strcmp(argv[i], "--info")) {
			want_info = 1;
		} else if (!strcmp(argv[i], "-h") || !strcmp(argv[i], "--help")) {
			usage();
			return 5;
		} else {
			usage();
			return 5;
		}
	}
	if (drain_ms < 0 || drain_ms > 30000) {
		drain_ms = 700;
	}

	irecv_client_t client = NULL;
	irecv_error_t err = irecv_open_with_ecid(&client, ecid_arg ? (uint64_t)strtoull(ecid_arg, NULL, 16) : 0);
	if (err != IRECV_E_SUCCESS || client == NULL) {
		fprintf(stderr, "STATUS: open:%s\n", irecv_strerror(err));
		return 2;
	}

	if (want_info) {
		const struct irecv_device_info* info = irecv_get_device_info(client);
		if (info) {
			fprintf(stderr, "STATUS: pid:0x%04x cpid:0x%04x\n", info->pid, info->cpid);
		} else {
			fprintf(stderr, "STATUS: pid:unknown\n");
		}
		irecv_close(client);
		return 0;
	}

	if (command == NULL) {
		usage();
		irecv_close(client);
		return 5;
	}
	if (command[0] == '\0' || strlen(command) >= MAX_COMMAND) {
		fprintf(stderr, "STATUS: invalid:length %zu\n", strlen(command));
		irecv_close(client);
		return 4;
	}

	irecv_event_subscribe(client, IRECV_RECEIVED, &received_cb, NULL);

	/* The phone may already have printed something (a prompt, a banner). Reading it first
	   keeps it out of the reply to this line only in the sense that it arrives first; the
	   caller is told the window, not the source of each byte. */
	irecv_receive(client);

	err = irecv_send_command_breq(client, command, (uint8_t)(irecv_command_is_breq(command) ? 1 : 0));
	if (err != IRECV_E_SUCCESS) {
		fprintf(stderr, "STATUS: send:%s\n", irecv_strerror(err));
		irecv_close(client);
		return 3;
	}

	double deadline = now_ms() + (double)drain_ms;
	while (now_ms() < deadline) {
		irecv_receive(client);
	}
	fprintf(stderr, "STATUS: sent:%s received:%s window:%d\n",
	        irecv_command_is_breq(command) ? "breq" : "plain",
	        received_any ? "yes" : "no", drain_ms);
	irecv_close(client);
	return 0;
}
