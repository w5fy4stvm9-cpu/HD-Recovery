/*
 * pcapd_selftest.c - prove the packet offsets on any machine, with no phone attached.
 *
 * The probe's job at the bench is to read real packets. This file proves the part of it
 * that does not need a phone: that pcapd_parse() reads the field at the offset the header
 * comment claims, in the byte order it claims. It builds packets in memory, parses them and
 * prints one line per check.
 *
 *   gcc -std=c99 -Wall -Wextra -o pcapd_selftest tools/pcapd_selftest.c && ./pcapd_selftest
 *
 * Exit code 0 when every check passes, 1 otherwise, so a build step can fail on it.
 */
#include <stdio.h>
#include <string.h>

#include "pcapd_packet.h"

static int failures = 0;

static void check(int ok, const char* what)
{
	printf("%s %s\n", ok ? "PASS" : "FAIL", what);
	if (!ok) {
		failures++;
	}
}

static void put_be32(unsigned char* p, uint32_t v)
{
	p[0] = (unsigned char)(v >> 24);
	p[1] = (unsigned char)(v >> 16);
	p[2] = (unsigned char)(v >> 8);
	p[3] = (unsigned char)v;
}

static void put_le32(unsigned char* p, uint32_t v)
{
	p[0] = (unsigned char)v;
	p[1] = (unsigned char)(v >> 8);
	p[2] = (unsigned char)(v >> 16);
	p[3] = (unsigned char)(v >> 24);
}

static void put_be16(unsigned char* p, uint16_t v)
{
	p[0] = (unsigned char)(v >> 8);
	p[1] = (unsigned char)v;
}

/* One packet with the fields the bench output shows, built by hand at the documented
   offsets so that a parser reading a different offset fails here rather than on his desk. */
static size_t build(unsigned char* b, size_t cap, uint32_t header_length, uint32_t packet_length,
                    uint8_t version, uint8_t iftype, uint16_t unit, uint32_t family, uint32_t pre,
                    uint32_t post, const char* ifname, uint32_t pid, const char* comm, uint32_t svc,
                    uint32_t epid, const char* ecomm, uint32_t secs, uint32_t usecs)
{
	memset(b, 0, cap);
	put_be32(b + 0, header_length);
	b[4] = version;
	put_be32(b + 5, packet_length);
	b[9] = iftype;
	put_be16(b + 10, unit);
	b[12] = 0;
	put_be32(b + 13, family);
	put_be32(b + 17, pre);
	put_be32(b + 21, post);
	memcpy(b + 25, ifname, strlen(ifname));
	put_le32(b + 41, pid);
	memcpy(b + 45, comm, strlen(comm));
	put_be32(b + 62, svc);
	put_le32(b + 66, epid);
	memcpy(b + 70, ecomm, strlen(ecomm));
	put_be32(b + 87, secs);
	put_be32(b + 91, usecs);
	/* the frame: a fixed byte per position, so a wrong frame offset shows up as wrong bytes */
	{
		uint32_t i;
		for (i = 0; i < packet_length; i++) {
			b[header_length + i] = (unsigned char)(0xA0u + (i & 0x0Fu));
		}
	}
	return (size_t)header_length + packet_length;
}

int main(void)
{
	unsigned char buf[512];
	struct pcapd_packet p;
	size_t n;
	int rc;

	/* An ordinary Wi-Fi packet: ethernet frame, so frame_pre_length is not zero. */
	n = build(buf, sizeof buf, PCAPD_FIXED_HEADER, 74, 1, 6, 0, 2, 14, 0, "en0", 212, "SpringBoard", 0, 1, "launchd",
	          1700000000u, 123456u);
	rc = pcapd_parse(buf, n, &p);
	check(rc == 0, "wifi packet parses");
	check(p.header_length == 95 && p.header_version == 1, "header_length 95 and version 1 read");
	check(p.packet_length == 74 && p.frame_len == 74, "packet_length read and the frame is that long");
	check(p.interface_type == 6 && p.unit == 0, "interface_type and unit read");
	check(p.protocol_family == 2 && p.frame_pre_length == 14 && p.frame_post_length == 0, "family and frame pre/post read");
	check(strcmp(p.interface_name, "en0") == 0, "interface_name read");
	check(p.pid == 212 && strcmp(p.comm, "SpringBoard") == 0, "pid and comm read");
	check(p.svc == 0 && p.epid == 1 && strcmp(p.ecomm, "launchd") == 0, "svc, epid and ecomm read");
	check(p.seconds == 1700000000u && p.microseconds == 123456u, "timestamp read");
	check(p.frame != NULL && p.frame[0] == 0xA0 && p.frame[15] == 0xAF, "frame starts at header_length with the frame's bytes");

	/* A cellular packet: no link header, frame_pre_length is zero, and the caller has to
	   prepend a synthetic Ethernet header to make a valid pcap. The parser only reports it. */
	n = build(buf, sizeof buf, PCAPD_FIXED_HEADER, 40, 1, 6, 0, 2, 0, 0, "pdp_ip", 77, "CommCenter", 0, 77, "CommCenter",
	          1700000001u, 5u);
	rc = pcapd_parse(buf, n, &p);
	check(rc == 0 && p.frame_pre_length == 0, "cellular packet parses and reports no link header");
	check(strcmp(p.interface_name, "pdp_ip") == 0 && p.pid == 77, "cellular interface and pid read");

	/* A header that grew: the parser must report the length it found, not assume 95. */
	n = build(buf, sizeof buf, 99, 10, 2, 6, 1, 2, 14, 0, "en1", 9, "kernel_task", 0, 0, "",
	          1700000002u, 0u);
	rc = pcapd_parse(buf, n, &p);
	check(rc == 0 && p.header_length == 99 && p.header_version == 2, "a longer header is reported as found");
	check(p.frame != NULL && p.frame[0] == 0xA0, "frame follows the longer header");

	/* The refusals: too short, and lengths that point outside the buffer. */
	check(pcapd_parse(buf, PCAPD_FIXED_HEADER - 1, &p) == -1, "a buffer shorter than the fixed header is refused");
	n = build(buf, sizeof buf, PCAPD_FIXED_HEADER, 400, 1, 6, 0, 2, 14, 0, "en0", 1, "x", 0, 0, "", 0, 0);
	check(pcapd_parse(buf, PCAPD_FIXED_HEADER + 8, &p) == -2, "a packet_length past the buffer is refused");
	/* Long enough to hold the fixed header, but the packet claims its header is shorter:
	   that means the field offsets are not the ones above, so it is refused rather than read. */
	n = build(buf, sizeof buf, 50, 60, 1, 6, 0, 2, 14, 0, "en0", 1, "x", 0, 0, "", 0, 0);
	check(n >= PCAPD_FIXED_HEADER && pcapd_parse(buf, n, &p) == -2,
	      "a header_length below the fixed header is refused");

	/* NUL-padded, not NUL-terminated: 17 bytes with no zero must not run past the field. */
	memset(buf, 0, sizeof buf);
	n = build(buf, sizeof buf, PCAPD_FIXED_HEADER, 4, 1, 6, 0, 2, 14, 0, "en0", 1, "abcdefghijklmnopq", 0, 0, "", 0, 0);
	memset(buf + 45, 'A', 17);
	rc = pcapd_parse(buf, n, &p);
	check(rc == 0 && strlen(p.comm) == 17, "a 17-byte process name is copied whole and terminated");

	printf("%s %d check(s) failed\n", failures ? "FAILED" : "OK", failures);
	return failures ? 1 : 0;
}
