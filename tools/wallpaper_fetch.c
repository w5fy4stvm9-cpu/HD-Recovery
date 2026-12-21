/*
 * wallpaper_fetch.c - the phone's own home-screen wallpaper, as a PNG file.
 *
 * Why this exists: the wallpaper is served by SpringBoard itself, over the lockdown service
 * `com.apple.springboardservices`. No command-line tool in the libimobiledevice set asks for
 * it - ideviceinfo reads properties, idevicescreenshot reads the framebuffer - so the app had
 * no way to show a customer's own screen. This tool asks the one question and writes the
 * answer to a file. It is a reader: it sends two read commands and nothing else, and there is
 * no setter anywhere in it (libimobiledevice has none either; the one an issue proposes is a
 * no-op on the device).
 *
 * The two commands, in the order they are tried:
 *
 *   1. {"command": "getWallpaperPreviewImage", "wallpaperName": "homescreen"}
 *      The rendered home-screen preview. This is the one that answers on current iOS: on
 *      iOS 18.5 the older command below drops the connection instead of replying
 *      (pymobiledevice3 issue 1450, where the maintainer points at this command instead).
 *   2. {"command": "getHomeScreenWallpaperPNGData"}
 *      The older command, kept as the fallback for iOS versions that answer it and not the
 *      preview. Both replies carry the image in `pngData`.
 *
 * What goes to the file: the PNG bytes, and nothing else, and only when they are a PNG (the
 * eight-byte signature is checked before anything is written). Every status goes to stderr as
 * one "STATUS: ..." line, so the caller can tell "this phone has no wallpaper to give" from
 * "the call failed" without parsing the image.
 *
 * Exit codes:
 *   0  the image was written
 *   2  no device answered (not connected, or not in a mode that has a SpringBoard)
 *   3  the phone did not accept this computer: locked, or the Trust prompt was not answered
 *   4  the phone refused the SpringBoard service (no SpringBoard in this mode)
 *   5  the service answered but carried no image
 *   6  the image could not be written
 *   7  bad usage
 *
 * Built against the same pinned libimobiledevice the engine builds (a7c6a13), using its
 * documented API: idevice_new_with_options, lockdownd_client_new_with_handshake,
 * lockdownd_start_service, property_list_service_client_new,
 * property_list_service_send_binary_plist, property_list_service_receive_plist.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <libimobiledevice/libimobiledevice.h>
#include <libimobiledevice/lockdown.h>
#include <libimobiledevice/property_list_service.h>
#include <plist/plist.h>

#define SERVICE "com.apple.springboardservices"
#define LABEL "HD Recovery wallpaper"
/* A phone wallpaper is a few megabytes at most. Anything larger is not one, and is refused
   rather than written to the technician's disk. */
#define MAX_BYTES (16u * 1024u * 1024u)

static const unsigned char PNG_SIGNATURE[8] = {0x89, 'P', 'N', 'G', '\r', '\n', 0x1a, '\n'};

static void status(const char *text)
{
	fprintf(stderr, "STATUS: %s\n", text);
	fflush(stderr);
}

static void usage(void)
{
	fprintf(stderr,
	        "usage: wallpaper_fetch -o <file.png> [-u <udid>] [-k homescreen|lockscreen]\n");
}

/* One request and its reply. Returns NULL when either half failed; the reply is owned by the
   caller and freed with plist_free(). */
static plist_t ask(property_list_service_client_t client, plist_t request)
{
	plist_t reply = NULL;
	if (property_list_service_send_binary_plist(client, request) != PROPERTY_LIST_SERVICE_E_SUCCESS) {
		return NULL;
	}
	if (property_list_service_receive_plist(client, &reply) != PROPERTY_LIST_SERVICE_E_SUCCESS) {
		if (reply) {
			plist_free(reply);
		}
		return NULL;
	}
	return reply;
}

/* The image out of a reply, or NULL. The buffer belongs to plist_free(). */
static const char *png_of(plist_t reply, uint64_t *size)
{
	plist_t node;
	char *data = NULL;
	uint64_t length = 0;

	if (!reply) {
		return NULL;
	}
	node = plist_dict_get_item(reply, "pngData");
	if (!node || plist_get_node_type(node) != PLIST_DATA) {
		return NULL;
	}
	plist_get_data_val(node, &data, &length);
	if (!data || length == 0) {
		free(data);
		return NULL;
	}
	if (length > MAX_BYTES) {
		status("the reply is larger than any wallpaper, so it was not written");
		free(data);
		return NULL;
	}
	if (length < sizeof(PNG_SIGNATURE) || memcmp(data, PNG_SIGNATURE, sizeof(PNG_SIGNATURE)) != 0) {
		status("the reply is not a PNG, so it was not written");
		free(data);
		return NULL;
	}
	*size = length;
	return data;
}

int main(int argc, char **argv)
{
	const char *out = NULL;
	const char *udid = NULL;
	const char *wallpaper = "homescreen";
	int i;
	idevice_t device = NULL;
	lockdownd_client_t lockdown = NULL;
	lockdownd_service_descriptor_t service = NULL;
	property_list_service_client_t client = NULL;
	plist_t request = NULL;
	plist_t reply = NULL;
	const char *image = NULL;
	uint64_t size = 0;
	int rc = 0;

	for (i = 1; i < argc; i++) {
		if (!strcmp(argv[i], "-o") && i + 1 < argc) {
			out = argv[++i];
		} else if (!strcmp(argv[i], "-u") && i + 1 < argc) {
			udid = argv[++i];
		} else if (!strcmp(argv[i], "-k") && i + 1 < argc) {
			wallpaper = argv[++i];
		} else if (!strcmp(argv[i], "-h") || !strcmp(argv[i], "--help")) {
			usage();
			return 7;
		} else {
			usage();
			return 7;
		}
	}
	if (!out) {
		usage();
		return 7;
	}
	if (strcmp(wallpaper, "homescreen") && strcmp(wallpaper, "lockscreen")) {
		status("only homescreen and lockscreen are asked for");
		return 7;
	}

	if (idevice_new_with_options(&device, udid, IDEVICE_LOOKUP_USBMUX) != IDEVICE_E_SUCCESS || !device) {
		status("no phone answered: connect it, or it is in a mode with no SpringBoard");
		return 2;
	}

	if (lockdownd_client_new_with_handshake(device, &lockdown, LABEL) != LOCKDOWN_E_SUCCESS || !lockdown) {
		status("the phone did not accept this computer: unlock it and answer Trust, then try again");
		idevice_free(device);
		return 3;
	}

	if (lockdownd_start_service(lockdown, SERVICE, &service) != LOCKDOWN_E_SUCCESS || !service) {
		status("this phone refused the SpringBoard service: it has no SpringBoard in this mode");
		lockdownd_client_free(lockdown);
		idevice_free(device);
		return 4;
	}

	if (property_list_service_client_new(device, service, &client) != PROPERTY_LIST_SERVICE_E_SUCCESS || !client) {
		status("the SpringBoard service would not open");
		lockdownd_service_descriptor_free(service);
		lockdownd_client_free(lockdown);
		idevice_free(device);
		return 4;
	}

	/* The preview first: it is the one that answers on current iOS. */
	request = plist_new_dict();
	plist_dict_set_item(request, "command", plist_new_string("getWallpaperPreviewImage"));
	plist_dict_set_item(request, "wallpaperName", plist_new_string(wallpaper));
	reply = ask(client, request);
	image = png_of(reply, &size);
	if (reply) {
		plist_free(reply);
		reply = NULL;
	}

	/* The older command, for the versions that answer it and not the preview. It is asked on
	   a fresh connection, because a refused command can take the first one down with it. */
	if (!image) {
		property_list_service_client_free(client);
		client = NULL;
		if (property_list_service_client_new(device, service, &client) == PROPERTY_LIST_SERVICE_E_SUCCESS && client) {
			request = plist_new_dict();
			plist_dict_set_item(request, "command", plist_new_string("getHomeScreenWallpaperPNGData"));
			reply = ask(client, request);
			image = png_of(reply, &size);
			if (reply) {
				plist_free(reply);
				reply = NULL;
			}
		}
	}

	if (image) {
		FILE *handle = fopen(out, "wb");
		if (!handle) {
			status("the image could not be opened for writing");
			rc = 6;
		} else {
			size_t written = fwrite(image, 1, (size_t)size, handle);
			if (fclose(handle) != 0 || written != (size_t)size) {
				status("the image could not be written in full");
				remove(out);
				rc = 6;
			} else {
				fprintf(stderr, "STATUS: ok %llu\n", (unsigned long long)size);
				rc = 0;
			}
		}
		free((void *)image);
	} else {
		status("the phone answered but carried no wallpaper image");
		rc = 5;
	}

	if (client) {
		property_list_service_client_free(client);
	}
	lockdownd_service_descriptor_free(service);
	lockdownd_client_free(lockdown);
	idevice_free(device);
	return rc;
}
