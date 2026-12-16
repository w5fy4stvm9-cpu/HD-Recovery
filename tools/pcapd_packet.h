/*
 * pcapd_packet.h - the bytes com.apple.pcapd sends, and nothing else.
 *
 * Each packet arrives as a plist whose payload is a fixed header followed by the frame:
 *
 *   offset size field
 *   0      4    header_length      big-endian
 *   4      1    header_version
 *   5      4    packet_length      big-endian
 *   9      1    interface_type
 *   10     2    unit               big-endian
 *   12     1    io
 *   13     4    protocol_family    big-endian
 *   17     4    frame_pre_length   big-endian
 *   21     4    frame_post_length  big-endian
 *   25     16   interface_name     NUL-padded
 *   41     4    pid                little-endian
 *   45     17   comm               NUL-padded, truncated by the kernel, may split UTF-8
 *   62     4    svc                big-endian
 *   66     4    epid               little-endian
 *   70     17   ecomm              NUL-padded
 *   87     4    seconds            big-endian
 *   91     4    microseconds       big-endian
 *   95         the frame, packet_length bytes, starting at header_length
 *
 * Where the layout comes from: the same field order and byte order as DevicePacket in
 * pymobiledevice3's services/pcapd.py (GPL-3.0; read for the layout only, no code taken).
 * header_length is read from the packet instead of assumed, because a header that grew is
 * a change we have to see rather than misread: pcapd_parse() returns the value it found and
 * the caller says so when it is not 95.
 *
 * Nothing here allocates, reads a file or touches a device, so tools/pcapd_selftest.c can
 * prove the offsets on any machine, with no phone and no libimobiledevice.
 */
#ifndef PCAPD_PACKET_H
#define PCAPD_PACKET_H

#include <stddef.h>
#include <stdint.h>
#include <string.h>

#define PCAPD_FIXED_HEADER 95

struct pcapd_packet {
	uint32_t header_length;
	uint8_t header_version;
	uint32_t packet_length;
	uint8_t interface_type;
	uint16_t unit;
	uint8_t io;
	uint32_t protocol_family;
	uint32_t frame_pre_length;
	uint32_t frame_post_length;
	char interface_name[17]; /* 16 bytes plus NUL */
	uint32_t pid;
	char comm[18]; /* 17 bytes plus NUL */
	uint32_t svc;
	uint32_t epid;
	char ecomm[18];
	uint32_t seconds;
	uint32_t microseconds;
	const unsigned char* frame;
	size_t frame_len;
};

static inline uint32_t pcapd_be32(const unsigned char* p)
{
	return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) | ((uint32_t)p[2] << 8) | (uint32_t)p[3];
}

static inline uint32_t pcapd_le32(const unsigned char* p)
{
	return ((uint32_t)p[3] << 24) | ((uint32_t)p[2] << 16) | ((uint32_t)p[1] << 8) | (uint32_t)p[0];
}

static inline uint16_t pcapd_be16(const unsigned char* p)
{
	return (uint16_t)(((uint16_t)p[0] << 8) | (uint16_t)p[1]);
}

/* NUL-padded means "may not be NUL-terminated": stop at the first zero and never read past
   the field. A process name cut mid-character by the kernel stays cut here; we do not
   repair bytes we cannot see the rest of. */
static inline void pcapd_copy_padded(char* dst, size_t dst_size, const unsigned char* src, size_t src_size)
{
	size_t i = 0;
	while (i < src_size && src[i] != 0 && i + 1 < dst_size) {
		dst[i] = (char)src[i];
		i++;
	}
	dst[i] = '\0';
}

/* 0 when the buffer holds one whole packet; -1 when it is shorter than the fixed header;
   -2 when header_length or packet_length points outside the buffer. */
static inline int pcapd_parse(const unsigned char* b, size_t n, struct pcapd_packet* out)
{
	if (b == NULL || out == NULL) {
		return -1;
	}
	if (n < PCAPD_FIXED_HEADER) {
		return -1;
	}
	memset(out, 0, sizeof(*out));
	out->header_length = pcapd_be32(b + 0);
	out->header_version = b[4];
	out->packet_length = pcapd_be32(b + 5);
	out->interface_type = b[9];
	out->unit = pcapd_be16(b + 10);
	out->io = b[12];
	out->protocol_family = pcapd_be32(b + 13);
	out->frame_pre_length = pcapd_be32(b + 17);
	out->frame_post_length = pcapd_be32(b + 21);
	pcapd_copy_padded(out->interface_name, sizeof(out->interface_name), b + 25, 16);
	out->pid = pcapd_le32(b + 41);
	pcapd_copy_padded(out->comm, sizeof(out->comm), b + 45, 17);
	out->svc = pcapd_be32(b + 62);
	out->epid = pcapd_le32(b + 66);
	pcapd_copy_padded(out->ecomm, sizeof(out->ecomm), b + 70, 17);
	out->seconds = pcapd_be32(b + 87);
	out->microseconds = pcapd_be32(b + 91);
	if (out->header_length < PCAPD_FIXED_HEADER) {
		return -2;
	}
	if ((size_t)out->header_length > n) {
		return -2;
	}
	if ((size_t)out->header_length + (size_t)out->packet_length > n) {
		return -2;
	}
	out->frame = b + out->header_length;
	out->frame_len = out->packet_length;
	return 0;
}

#endif /* PCAPD_PACKET_H */
