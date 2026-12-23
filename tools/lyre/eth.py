"""Ethernet frames for fw/eth_tx.s: what the host writes into the transmitting engine's memory."""
import zlib

def frame(dst, src, ethertype, payload):
    """A complete frame: addresses, type, payload padded to 46 bytes, frame check sequence."""
    body = bytes(dst) + bytes(src) + ethertype.to_bytes(2, "big") + bytes(payload).ljust(46, b"\0")
    return body + zlib.crc32(body).to_bytes(4, "little")

def _sum16(data):
    data = bytes(data) + b"\0" * (len(data) & 1)
    s = sum(data[i] << 8 | data[i + 1] for i in range(0, len(data), 2))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF

def udp(src_mac, src_ip, dst_ip, sport, dport, data, dst_mac=b"\xff" * 6):
    """A UDP datagram in an IPv4 packet in a frame (broadcast unless dst_mac is given)."""
    ip = lambda a: bytes(int(x) for x in a.split("."))
    u = sport.to_bytes(2, "big") + dport.to_bytes(2, "big") + (8 + len(data)).to_bytes(2, "big") + b"\0\0" + bytes(data)
    h = bytes([0x45, 0]) + (20 + len(u)).to_bytes(2, "big") + bytes([0, 0, 0, 0, 64, 17, 0, 0]) + ip(src_ip) + ip(dst_ip)
    h = h[:10] + _sum16(h).to_bytes(2, "big") + h[12:]
    pseudo = ip(src_ip) + ip(dst_ip) + bytes([0, 17]) + len(u).to_bytes(2, "big")
    u = u[:6] + (_sum16(pseudo + u) or 0xFFFF).to_bytes(2, "big") + u[8:]
    return frame(dst_mac, src_mac, 0x0800, h + u)

def image(frm):
    """The words for the transmitter's buffer: length in bytes, then two bytes per word."""
    frm = bytes(frm)
    padded = frm + b"\0" * (len(frm) & 1)
    return [len(frm)] + [padded[i] | padded[i + 1] << 8 for i in range(0, len(padded), 2)]
