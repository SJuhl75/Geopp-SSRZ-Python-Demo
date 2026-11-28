import sys
import socket
import base64
#  curl http://mgex.igs-ip.net:2101|grep RTCM3

## https://igs.org/mgex/data-products/#bce
#https://mgex.igs-ip.net/home

# Simple NTRIP client for RTCM3EPH-MGEX-GAL
def download_rtcm3eph_ntrip(
    caster_host="mgex.igs-ip.net",
    caster_port=2101,
    mountpoint="RTCM3EPH-MGEX-GAL",
    user="",
    password="",
    max_bytes=1024*1024*5  # 5 MB max
):
    """
    Download RTCM3EPH ephemeris data from NTRIP caster.
    """
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(10)
        s.connect((caster_host, caster_port))
        credentials = base64.b64encode(f"{user}:{password}".encode()).decode()
        req = (
            f"GET /{mountpoint} HTTP/1.0\r\n"
            f"User-Agent: NTRIP PythonClient/1.0\r\n"
            f"Accept: */*\r\n"
            f"Connection: close\r\n"
            f"Authorization: Basic {credentials}\r\n\r\n"
        )
        s.sendall(req.encode())
        response = b""
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            response += chunk
            if len(response) > max_bytes:
                print("[WARN] Downloaded data exceeds max_bytes limit.", file=sys.stderr)
                break
        s.close()
        # Remove HTTP headers
        header_end = response.find(b"\r\n\r\n")
        if header_end != -1:
            data = response[header_end+4:]
        else:
            data = response
        return data
    except Exception as e:
        print(f"Error downloading data via NTRIP: {e}", file=sys.stderr)
        return None


def main():
    print("Connecting to RTCM3EPH-MGEX-GAL NTRIP caster for continuous stream...")
    user = ""
    password = ""
    mountpoint = "RTCM3EPH-MGEX-GAL"
    caster_host = "mgex.igs-ip.net"
    caster_port = 2101
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(10)
        s.connect((caster_host, caster_port))
        credentials = base64.b64encode(f"{user}:{password}".encode()).decode()
        req = (
            f"GET /{mountpoint} HTTP/1.0\r\n"
            f"User-Agent: NTRIP PythonClient/1.0\r\n"
            f"Accept: */*\r\n"
            f"Connection: close\r\n"
            f"Authorization: Basic {credentials}\r\n\r\n"
        )
        s.sendall(req.encode())
        # Read and skip HTTP headers
        buffer = b""
        while b"\r\n\r\n" not in buffer:
            chunk = s.recv(4096)
            if not chunk:
                print("[ERROR] Connection closed before data.")
                return
            buffer += chunk
        header_end = buffer.find(b"\r\n\r\n")
        data = buffer[header_end+4:]
        # Now read and decode RTCM3 messages continuously
        def parse_rtcm3_messages_stream(sock, initial_data):
            data = initial_data
            i = 0
            while True:
                # Fill buffer if not enough for header
                while i+3 > len(data):
                    more = sock.recv(4096)
                    if not more:
                        print("[INFO] Stream ended.")
                        return
                    data += more
                # Find preamble
                if data[i] != 0xD3:
                    i += 1
                    continue
                # Fill buffer for header
                while i+3 > len(data):
                    more = sock.recv(4096)
                    if not more:
                        print("[INFO] Stream ended.")
                        return
                    data += more
                header = data[i:i+3]
                preamble = header[0]
                reserved = (header[1] & 0xFC) >> 2
                length = ((header[1] & 0x03) << 8) | header[2]
                msg_start = i+3
                msg_end = msg_start + length
                # Fill buffer for message and CRC
                while msg_end+3 > len(data):
                    more = sock.recv(4096)
                    if not more:
                        print("[INFO] Stream ended.")
                        return
                    data += more
                msg = data[msg_start:msg_end]
                crc = data[msg_end:msg_end+3]
                if len(msg) < 2:
                    i += 1
                    continue
                msg_type = (msg[0] << 4) | (msg[1] >> 4)
                print("\n--- RTCM3 MESSAGE ---")
                print(f"Offset: {i}")
                print(f"Type: {msg_type}")
                print(f"Length: {length}")
                print(f"Header: {header.hex()}")
                print(f"Payload (hex): {msg.hex()}")
                try:
                    ascii_payload = msg.decode('ascii')
                    print(f"Payload (ascii): {ascii_payload}")
                except Exception:
                    pass
                print(f"CRC: {crc.hex()}")
                i = msg_end + 3
        parse_rtcm3_messages_stream(s, data)
        s.close()
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)

if __name__ == "__main__":
    main()