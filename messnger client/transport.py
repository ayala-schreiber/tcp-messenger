"""
transport.py — TCP framing for tcp_chat



Frame format:
    4-byte big-endian length-prefixed UTF-8 JSON

Limits:
    MAX_FRAME_SIZE = 4 MiB
"""

import json
import socket
import struct

from errors import ProtocolError, NetworkError, TooLargeError

from protocol import MAX_FRAME_SIZE


_LENGTH_FIELD_SIZE = 4           # 4 bytes big-endian length prefix


def send_json_frame(connection, payload_object):
    """
    Serialize payload_object to JSON and send the frame.

    Raises:
        ProtocolError    invalid JSON serialization
        TooLargeError    JSON exceeds MAX_FRAME_SIZE
        NetworkError     socket send failure
    """
    try:
        json_bytes = json.dumps(payload_object).encode("utf-8")
    except (TypeError, ValueError):
        raise ProtocolError("Failed to encode JSON payload")

    size_in_bytes = len(json_bytes)
    if size_in_bytes > MAX_FRAME_SIZE:
        raise TooLargeError("JSON frame exceeds MAX_FRAME_SIZE")

    length_header = struct.pack(">I", size_in_bytes)

    try:
        connection.sendall(length_header)
        connection.sendall(json_bytes)
    except socket.timeout:
        raise NetworkError("Socket send timed out")
    except OSError:
        raise NetworkError("Socket send failed")


def receive_json_frame(connection):
    """
    Receive a length-prefixed JSON frame.


       Read exactly 4 bytes (big-endian length)
       Validate length against MAX_FRAME_SIZE
       Read exactly 'length' bytes
       Decode and parse JSON

    Raises:
        ProtocolError   malformed length header or invalid JSON
        TooLargeError   declared length exceeds MAX_FRAME_SIZE
        NetworkError    connection closed or recv error
    """
    length_bytes = _read_exact(connection, _LENGTH_FIELD_SIZE)
    if length_bytes is None:
        raise NetworkError("Connection closed before receiving frame length")

    try:
        declared_length = struct.unpack(">I", length_bytes)[0]
    except struct.error:
        raise ProtocolError("Invalid frame length header")

    if declared_length > MAX_FRAME_SIZE:
        raise TooLargeError("Incoming frame exceeds MAX_FRAME_SIZE")

    json_bytes = _read_exact(connection, declared_length)
    if json_bytes is None:
        raise NetworkError("Connection closed while receiving frame body")

    try:
        text = json_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise ProtocolError("Payload is not valid UTF-8")

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        raise ProtocolError("Payload is not valid JSON")


def _read_exact(connection, number_of_bytes):
    """
    Read exactly number_of_bytes from the socket.

    Returns:
        bytes – the data read
        None  – if the connection closed before all bytes arrived

    Raises:
        NetworkError – for socket errors (timeout, recv failure)
    """
    buffer = b""
    remaining = number_of_bytes

    while remaining > 0:
        try:
            chunk = connection.recv(remaining)
        except socket.timeout:
            raise NetworkError("Socket timed out while receiving data")
        except OSError:
            raise NetworkError("Socket receive failed")

        if not chunk:
            return None  # EOF before all bytes arrived

        buffer += chunk
        remaining -= len(chunk)

    return buffer
