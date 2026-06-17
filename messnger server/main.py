"""
main.py — entry point for the tcp_chat server.

Responsibilities:
   Parse command-line arguments (host, port, debug).
   Create a single shared Store instance.
   Create a TCP listening socket and accept clients.
   Start one thread per client connection.
   For each client:
      * Receive JSON frames using transport.receive_json_frame().
      * Validate the request shape.
      * Dispatch to handlers.dispatch_operation().
      * Send back a JSON response with transport.send_json_frame().
"""

import argparse
import socket
import threading
import sys

from transport import send_json_frame, receive_json_frame
from store import Store
from handlers import dispatch_operation
from errors import ChatError, BadRequestError, NetworkError, ProtocolError

# Default values for server
DEFAULT_LISTEN_HOST = "0.0.0.0"
DEFAULT_LISTEN_PORT = 5555


def make_error_response(error):
    """
    Turn a ChatError (or any Exception) into a JSON-ready error response.

    This mirrors the behavior of helpers in handlers.py
    """
    if not isinstance(error, ChatError):
        # Generic ChatError with default code (4900).
        error = ChatError(str(error))
    return {"ok": False, "error": error.to_dict()}


def handle_client(connection, client_address, store, debug):
    """
    Handle all requests for a single client connection.

    This function runs in its own thread for each accepted client.
    It reads one JSON frame at a time, processes it, and sends a response.
    """
    if debug:
        print("Client connected from", client_address)

    try:
        while True:
            try:
                request = receive_json_frame(connection)
            except NetworkError as error:
                # Connection closed or network failure.
                if debug:
                    print("Network error with", client_address, ":", error)
                break
            except ProtocolError as error:
                # Framing or JSON-level problem. Send one error, then close.
                if debug:
                    print("Protocol error with", client_address, ":", error)
                try:
                    response = make_error_response(error)
                    send_json_frame(connection, response)
                except Exception:
                    # If sending fails, nothing more to do.
                    pass
                break

            if debug:
                print("Request from", client_address, ":", request)

            try:
                # Basic validation for the top-level request.
                if not isinstance(request, dict):
                    raise BadRequestError("Top-level JSON must be an object")

                operation_name = request.get("op")
                raw_args = request.get("args")

                if not isinstance(operation_name, str):
                    raise BadRequestError("Request must include string field 'op'")

                # Handlers will validate raw_args more deeply.
                response = dispatch_operation(operation_name, raw_args, store)

            except ChatError as error:
                # Known, structured error.
                response = make_error_response(error)
                if debug:
                    print("ChatError while handling request from", client_address, ":", error)

            except Exception as error:
                # Unexpected bug. Do not crash the server.
                response = make_error_response(error)
                if debug:
                    print("Unexpected error while handling request from",
                          client_address, ":", repr(error))

            try:
                send_json_frame(connection, response)
            except NetworkError as error:
                if debug:
                    print("Network error while sending response to",
                          client_address, ":", error)
                break

    finally:
        try:
            connection.close()
        except Exception:
            pass
        if debug:
            print("Client disconnected:", client_address)


def start_server(listen_host, listen_port, debug):
    """
    Start the tcp_chat server.

     Binds and listens on (listen_host, listen_port)
     Accepts connections in a loop
     Spawns one thread per client
     Stops when Ctrl+C (KeyboardInterrupt) is pressed
    """
    store = Store()

    listening_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listening_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

    try:
        listening_socket.bind((listen_host, listen_port))
        listening_socket.listen()
        listening_socket.settimeout(1.0)  # non-blocking accept with 1s timeout
    except OSError as error:
        print("Failed to bind to %s:%d:" % (listen_host, listen_port), error, file=sys.stderr)
        listening_socket.close()
        return

    print("tcp_chat server listening on %s:%d" % (listen_host, listen_port))
    print("Press Ctrl+C in this window to stop the server.")

    client_threads = []

    try:
        while True:
            try:
                connection, client_address = listening_socket.accept()
            except socket.timeout:
                # No incoming connection within 1 second.
                # Just loop again so Ctrl+C can be processed.
                continue
            except OSError as error:
                # Real accept error (e.g., socket closed during shutdown)
                print("Accept failed:", error, file=sys.stderr)
                break

            client_thread = threading.Thread(
                target=handle_client,
                args=(connection, client_address, store, debug),
                daemon=True,
            )
            client_thread.start()
            client_threads.append(client_thread)

    except KeyboardInterrupt:
        print("\nShutting down server (Ctrl+C).")

    finally:
        try:
            listening_socket.close()
        except Exception:
            pass

        for thread in client_threads:
            try:
                thread.join(timeout=2.0)
            except Exception:
                pass

        print("Server stopped.")



def parse_command_line_arguments():
    """
    Parse command-line arguments for the server.

    Supported options:
      --host   Host or IP address to bind (default: 0.0.0.0).
      --port   TCP port number to listen on (default: 5555).
      --debug  Enable debug prints.
    """
    parser = argparse.ArgumentParser(description="tcp_chat server")
    parser.add_argument(
        "--host",
        default=DEFAULT_LISTEN_HOST,
        help="Host or IP to bind (default: %s)" % DEFAULT_LISTEN_HOST,
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_LISTEN_PORT,
        help="TCP port to listen on (default: %d)" % DEFAULT_LISTEN_PORT,
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug logging",
    )
    return parser.parse_args()


if __name__ == "__main__":
    arguments = parse_command_line_arguments()
    start_server(arguments.host, arguments.port, arguments.debug)
