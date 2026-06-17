"""
api.py  client API for tcp_chat.

This module provides the ClientAPI class, which wraps a single
TCP connection to the tcp_chat server and exposes  methods:

    register(username)
    list_users(requester_username)
    send_text(sender_username, recipient_username, text)
    fetch(username)
    ack(username, message_ids)
    create_group(creator_username, group_name, member_usernames)
    send_group_text(sender_username, group_name, text)
    send_file(sender_username, recipient_username, file_path)
    list_groups(requester_username)



"""


import socket
import sys
import os
import base64
import uuid

from errors import NetworkError, ProtocolError, NotImplementedYetError
from transport import send_json_frame, receive_json_frame
from protocol import KIND_TEXT, TIMEOUT_SECONDS, OP_SEND_FILE_BEGIN, OP_FILE_CHUNK, OP_SEND_FILE_COMMIT, OP_SEND_FILE_ABORT, DEFAULT_FILE_CHUNK_BYTES, MAX_FILE_SIZE, OP_DOWNLOAD_FILE

class ClientAPI:
    """
    High level wrapper over a single TCP connection to the tcp_chat server.
    """

    def __init__(self, host="127.0.0.1", port=5555):
        """
        Create a new ClientAPI and connect to the server.

        The connection is long-lived multiple requests are sent over
        the same TCP socket. If a timeout occurs, the connection is
        marked dead and a new one will be opened on the next request.

        Raises:
            NetworkError  if the initial TCP connection cannot be created.
        """
        self.host = host
        self.port = port
        self.connection = None
        self.is_closed = False

        # Set to True if to enable debug logging to stderr.
        self.debug = False

        # Open the first connection immediately.
        self._connect()


    # implement with to ensure program always closes connection properly
    def __enter__(self):
        """
        Support use in a 'with' statement.

        """
        return self

    def __exit__(self, exc_type, exc, tb):
        """
        Ensure the connection is closed when leaving a 'with' block.
        """
        self.close()




    def _log_debug(self, message):
        """
        Print a debug message to stderr if debug mode is enabled.
        """
        if self.debug:
            print("[ClientAPI] " + message, file=sys.stderr)

    def _connect(self):
        """
        Open a new TCP connection and configure basic timeouts.

        Raises:
            NetworkError  if the connection cannot be made.
        """
        if self.is_closed:
            raise NetworkError("Client connection is permanently closed")

        self._log_debug("Opening new TCP connection to %s:%s" %
                        (self.host, self.port))

        try:
            connection = socket.create_connection(
                (self.host, self.port),
                TIMEOUT_SECONDS,
            )
        except socket.timeout:
            raise NetworkError("Timed out while trying to connect to server")
        except OSError as error:
            raise NetworkError("Failed to connect to server: " + repr(error))

        connection.settimeout(TIMEOUT_SECONDS)
        self.connection = connection

    def _mark_connection_dead(self, error):
        """
        Mark the current connection as unusable and close the socket.

        This is called after network-level failures (timeout, EOF, etc.),
        so that the next request will open a fresh TCP connection.
        """
        self._log_debug(
            "Marking connection dead after network error: %r" % (error,)
        )
        if self.connection is not None:
            try:
                self.connection.close()
            except OSError:
                pass
        self.connection = None

    def _ensure_connection_open(self):
        """
        Ensure there is a live connection.

        If the ClientAPI is not permanently closed and there is no
        current connection (for example, after a timeout), this method
        will open a new TCP connection.
        """
        if self.is_closed:
            raise NetworkError("Client connection is permanently closed")

        if self.connection is None:
            self._connect()

    def close(self):
        """
        Permanently close the underlying TCP connection.

        After this call, no further requests may be sent with this
        ClientAPI instance. This is intended for the program's exit
        path
        """
        if self.is_closed:
            return

        self.is_closed = True

        if self.connection is not None:
            try:
                self.connection.close()
            except OSError:
                pass
            finally:
                self.connection = None

    def _send_request(self, operation_name, arguments):
        """
        Internal helper for sending a request and receiving the response.



        Raises:
            ValueError      if arguments are not a dictionary.
            NetworkError    if the connection fails during send/receive.
            ProtocolError   if the server sends malformed JSON.
        """
        self._ensure_connection_open()

        if not isinstance(arguments, dict):
            raise ValueError("arguments must be a dictionary")

        if not isinstance(operation_name, str):
            raise ValueError("operation_name must be a string")

        request = {
            "op": operation_name,
            "args": arguments,
        }

        try:
            send_json_frame(self.connection, request)
            response = receive_json_frame(self.connection)
        except NetworkError as error:
            # Any NetworkError means the connection is not trustworthy anymore.
            self._mark_connection_dead(error)

            text = str(error)


            # Log and tell the caller the operation failed, but do NOT
            # force the user to reconnect manually. Next request will
            # automatically open a new connection.
            if "timed out" in text:
                self._log_debug(
                    "Timeout talking to server; "
                    "connection will be reopened on next request"
                )
                raise NetworkError(
                    "Server did not respond (timeout). "
                    "Please try the operation again."
                )

            # errors that are not a timeout  are forwarded as-is.
            raise

        if not isinstance(response, dict):
            # Malformed JSON is a protocol-level bug, not just a dead socket.
            raise ProtocolError("Server response is not a JSON object")

        return response



    def register(self, username):
        """
        Register a new user on the server.

        Arguments:
            username   the desired username as a string.

        Returns:
            Server response dictionary.



        The client should call this once at startup and then remember
        the chosen username for the rest of the program run. If the TCP
        connection is later dropped and re-opened, there is no need to
        register again, as the server keeps registration in its store.
        """
        arguments = {
            "username": username,
        }
        return self._send_request("REGISTER", arguments)

    def list_users(self, requester_username):
        """
        Ask the server for the list of other registered users.

        The server expects the requesting user in the "user" field and
        will exclude this username from the returned list.




        """
        arguments = {
            "user": requester_username,
        }
        return self._send_request("LIST", arguments)

    def list_groups(self, requester_username):
        """
        Ask the server for the list of existing groups.
        """
        arguments = {
            "user": requester_username,
        }
        return self._send_request("LIST_GROUPS", arguments)



    def send_text(self, sender_username, recipient_username, text):
        """
        Send a text message from one user to another.




        """
        arguments = {
            "from": sender_username,
            "to": recipient_username,
            "type": KIND_TEXT,
            "text": text,
        }
        return self._send_request("SEND", arguments)
        

    def send_group_text(self, sender_username, group_name, text):
        """
        used for sending a text message from one user to a group.



        """
        arguments = {
            "from": sender_username,
            "group": group_name,
            "type": KIND_TEXT,
            "text": text,
        }
        return self._send_request("SEND_GROUP", arguments)


    def fetch(self, username):
        """
        Fetch all pending messages for the given user.


        """
        arguments = {
            "user": username,
        }
        return self._send_request("FETCH", arguments)

    def ack(self, username, message_ids):
        """
        Acknowledge (delete) messages that have been successfully processed.


        """
        if not isinstance(message_ids, list):
            raise ValueError("message_ids must be a list")

        arguments = {
            "user": username,
            "ids": message_ids,
        }
        return self._send_request("ACK", arguments)

    def create_group(self, creator_username, group_name, member_usernames):
        """
        Initiates to create a new chat group on the server.

        This method packages the creator and member list, and sends the
        CREATE_GROUP operation to the server for validation and storage.


        """
        arguments = {
            "creator": creator_username,
            "group": group_name,
            "members": member_usernames,
        }
        return self._send_request("CREATE_GROUP", arguments)

    def send_file(self, sender_username, recipient_username, file_path):
        """
        Initiates and manages the chunked file transfer protocol to the server.


        """


        MAX_FILE_SIZE = 128 * 1024 * 1024
        DEFAULT_FILE_CHUNK_BYTES = 512 * 1024

        if not os.path.exists(file_path):
            return {"ok": False, "error": {"code": 404, "msg": "File not found"}}

        file_size = os.path.getsize(file_path)
        if file_size == 0:
             return {"ok": False, "error": {"code": 400, "msg": "File is empty"}}

        if file_size > MAX_FILE_SIZE:
             return {"ok": False, "error": {"code": 400, "msg": "File too large"}}

        file_id = str(uuid.uuid4())
        file_name = os.path.basename(file_path)
        
        print(f"Starting file transfer: {file_name} ({file_size} bytes)")

        try:
            args = {
                "file_id": file_id,
                "from": sender_username,
                "to": recipient_username,
                "name": file_name,
                "total_bytes": file_size,
                "chunk_bytes": DEFAULT_FILE_CHUNK_BYTES,
            }
            
            response = self._send_request("SEND_FILE_BEGIN", args)
            
            if not response.get("ok"):
                return response 

            print("Server accepted. Sending chunks...")
            with open(file_path, "rb") as my_file:
                while True:
                    data = my_file.read(DEFAULT_FILE_CHUNK_BYTES)
                    if not data:
                        break 
                    
                    data_as_text = base64.b64encode(data).decode("utf-8")
                    chunk_args = {
                        "file_id": file_id, 
                        "data_b64": data_as_text
                    }
                    chunk_resp = self._send_request("FILE_CHUNK", chunk_args)
                    
                    if not chunk_resp.get("ok"):
                        print("Chunk failed. Aborting...")
                        self._send_request("SEND_FILE_ABORT", {"file_id": file_id})
                        return chunk_resp

            print("All chunks sent. Committing...")
            final_response = self._send_request("SEND_FILE_COMMIT", {"file_id": file_id})
            return final_response

        except Exception as e:
            print(f"Error inside send_file: {e}")
            return {"ok": False, "error": {"code": 500, "msg": str(e)}}

    def download_file(self, file_id, save_path):
        """
        Request file download and save to disk.
        """
        args = {"file_id": file_id}
        response = self._send_request("DOWNLOAD_FILE", args)

        if not response.get("ok"):
            return response 

        data = response.get("data", {})
        data_b64 = data.get("data_b64")

        try:
            file_bytes = base64.b64decode(data_b64)
            with open(save_path, "wb") as f:
                f.write(file_bytes)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": {"msg": str(e)}}