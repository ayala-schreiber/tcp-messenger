"""
handlers.py — operation handlers for the tcp_chat server.

Each handler:
   Receives a plain args dict and a shared Store instance.
   Performs validation and calls Store methods.
   Returns a JSON-ready dict


"""

import base64
import threading
import os

from errors import (
    ChatError,
    BadRequestError,
    ValidationError,
    UserNotFoundError,
    UsernameTakenError,
    NameConflictError,
    QueueEmptyError,
    NotImplementedYetError,
    TooLargeError,
    StateError,
    GroupNotFoundError,
)

from protocol import (
    OP_REGISTER,
    OP_LIST,
    OP_SEND,
    OP_FETCH,
    OP_ACK,
    OP_SEND_GROUP,
    OP_CREATE_GROUP,
    OP_SEND_FILE_BEGIN,
    OP_FILE_CHUNK,
    OP_SEND_FILE_COMMIT,
    OP_SEND_FILE_ABORT,
    OP_DOWNLOAD_FILE,
    KIND_TEXT,
    MAX_TEXT_SIZE,
    MAX_FILE_SIZE,
    is_ascii_name_valid,
    normalize_name, OP_LIST_GROUPS,
)
"""
Saves file contents in memory during transfer
"""
FILE_BUFFERS_LOCK = threading.Lock()
FILE_BUFFERS = {}
SERVER_FILES_DIR = "server_files"

def _make_success(data):
    """
    Build a successful response wrapper.
    """
    if data is None:
        data = {}
    return {"ok": True, "data": data}


def _make_error(error):
    """
    Build an error response wrapper from a ChatError.
    """
    if not isinstance(error, ChatError):
        error = ChatError(str(error))
    return {"ok": False, "error": error.to_dict()}


def _require_args_dict(raw_args):
    """
    Ensure that raw_args is a dict.
    Raises BadRequestError if not.
    """
    if not isinstance(raw_args, dict):
        raise BadRequestError("Request 'args' must be a JSON object")
    return raw_args


def _require_username_field(args, field_name):
    """
    Read a username field from args, normalize and validate it.

    Returns the normalized username string.

    Raises:
        BadRequestError   if field is missing or not a string.
        ValidationError   if the value fails protocol name rules.
    """
    if field_name not in args:
        raise BadRequestError("Missing required field: %s" % field_name)

    raw_value = args[field_name]
    if not isinstance(raw_value, str):
        raise BadRequestError("Field %s must be a string" % field_name)

    normalized = normalize_name(raw_value)
    if not is_ascii_name_valid(normalized):
        raise ValidationError("Invalid name in field: %s" % field_name)

    return normalized


def handle_register(raw_args, store):
    """
    Handle the REGISTER operation.

    Args:
        raw_args: request["args"] dict
        store:    shared Store instance

    Returns:
        JSON-ready response dict.
    """
    try:
        args = _require_args_dict(raw_args)

        username = _require_username_field(args, "username")


        store.add_user(username)

        return _make_success({"username": username})

    except ChatError as error:
        return _make_error(error)


def handle_list(raw_args, store):
    """
    Handle the LIST operation.

    The LIST operation returns the sorted list of registered usernames,
    excluding the user who made the request.
    """
    try:
        args = _require_args_dict(raw_args)

        # The client must specify which user is asking.
        requester = _require_username_field(args, "user")

        users = store.list_users()

        if requester not in users:
            # Refuse LIST for unknown users.
            raise UserNotFoundError("Unknown user: %s" % requester)

        visible_users = [username for username in users if username != requester]

        return _make_success({"users": visible_users})

    except ChatError as error:
        return _make_error(error)


def handle_send(raw_args, store):
    """
    Handle the SEND operation for direct text messages.

    Validates sender and recipient usernames, enforces type == KIND_TEXT,
    checks the text size against MAX_TEXT_SIZE (in UTF-8 bytes), and
    enqueues a single text message into the recipient's queue.



    """
    try:
        args = _require_args_dict(raw_args)

        sender = _require_username_field(args, "from")
        recipient = _require_username_field(args, "to")

        message_type = args.get("type")
        if message_type != KIND_TEXT:

            raise NotImplementedYetError("Only text messages are implemented for SEND")

        if "text" not in args:
            raise BadRequestError("Missing required field: text")

        text = args["text"]
        if not isinstance(text, str):
            raise BadRequestError("Field text must be a string")

        # Enforce an upper bound on the text size .
        # We use UTF-8 byte length to be consistent with frame limits.
        encoded = text.encode("utf-8")
        if len(encoded) > MAX_TEXT_SIZE:
            raise TooLargeError("Text message is too large")

        # Ensure the sender is a known user as well.
        if sender not in store.list_users():
            raise UserNotFoundError("Unknown sender: %s" % sender)

        # Enqueue the text message for the recipient.
        store.enqueue_text(sender, recipient, text)


        return _make_success({"delivered_to": [recipient]})

    except ChatError as error:
        return _make_error(error)


def handle_fetch(raw_args, store):
    """
    Handle the FETCH operation.


    Returns all queued messages for that user without deleting them.
    (deletion is done after ack)

    If the user's queue is empty, Store.fetch_all will raise QueueEmptyError.
    The server loop converts that into a structured JSON error for the client.
    """
    try:
        args = _require_args_dict(raw_args)

        username = _require_username_field(args, "user")

        messages = store.fetch_all(username)

        return _make_success({"messages": messages})

    except ChatError as error:
        return _make_error(error)


def handle_ack(raw_args, store):
    """
    Handle the ACK operation.

    Validates the username and list of integer message IDs, removes any
    matching messages from the user's queue, and echoes back the list of
    acknowledged IDs in the response.



    """
    try:
        args = _require_args_dict(raw_args)

        username = _require_username_field(args, "user")

        if "ids" not in args:
            raise BadRequestError("Missing required field: ids")

        raw_ids = args["ids"]
        if not isinstance(raw_ids, list):
            raise BadRequestError("Field ids must be a list of integers")

        message_ids = []
        for value in raw_ids:
            if not isinstance(value, int):
                raise ValidationError("All ids must be integers")
            message_ids.append(value)

        # Remove the acknowledged messages from the user's queue.
        store.delete_ids(username, message_ids)

        #  echo the ids in "acknowledged".
        return _make_success({"acknowledged": message_ids})

    except ChatError as error:
        return _make_error(error)


def handle_create_group(raw_args, store):
    """
    Handle the CREATE_GROUP operation.

    Validates the creator, group name, and list of members. Creates a new
    group in the store with the specified members, ensuring the creator exists
    and the group name is unique.

    Raises:
        BadRequestError if members list is missing or wrong or creator is unknown
    """
    
    try:
        args = _require_args_dict(raw_args)

        creator = _require_username_field(args, "creator")
        group_name = _require_username_field(args, "group")

        if "members" not in args:
            raise BadRequestError("Missing required field: members")

        raw_members = args["members"]
        if not isinstance(raw_members, list):
            raise BadRequestError("Field members must be a list of usernames")
        all_members_set = set(raw_members)
        all_members_set.add(creator) 
        final_members_list = list(all_members_set)

       # Check if the group creator is an existing user

        if creator not in store.list_users():
            raise UserNotFoundError("Unknown creator user: %s" % creator)
    

        store.add_group(group_name, final_members_list)

        final_members = store.get_group_members(group_name)

        return _make_success({
            "group": group_name,
            "members": final_members,
            "creator": creator
        })

    except ChatError as error:
        return _make_error(error)

def handle_send_group(raw_args, store):
    """
    Handle the SEND_GROUP operation.

    Validates the sender and group name, retrieves the list of group members,
    and enqueues the text message for each member found in the group.

    Raises:
        BadRequestError if message text is empty
        UserNotFoundError if sender is unknown
    """
    try:
        args = _require_args_dict(raw_args)
        sender = _require_username_field(args, "from")
        group_name = _require_username_field(args, "group")
        text = args.get("text", "")
        
        if not text:
            raise BadRequestError("Message text cannot be empty")
            
        # "Verify that the sender and the group exist
        if sender not in store.list_users():
            raise UserNotFoundError("Unknown sender: %s" % sender)

        # Retrieves the list of group members from the store
        members = store.get_group_members(group_name)
        members_list_str = ", ".join(members)
        tagged_text = "\nGROUP NAME: " + group_name
        tagged_text = tagged_text + "\nMEMBERS: " + members_list_str
        tagged_text = tagged_text + "\nmessage content: " + text
        
        # ----------------------------------------------------


        # We go through each user in the group and send them the message.

        delivered_to = []
        for member_name in members:
            
            if member_name == sender:
                continue


            store.enqueue_text(sender, member_name, tagged_text)
            delivered_to.append(member_name) 

        return _make_success({
            "group": group_name,
            "delivered_to": delivered_to 
        })

    except ChatError as error:
        return _make_error(error)

def handle_list_groups(raw_args, store):
    """
    Handle the LIST_GROUPS operation.

    Returns the sorted list of existing group names.

    Raises: UserNotFoundError if requester is unknown
    """
    try:
        args = _require_args_dict(raw_args)

        requester = _require_username_field(args, "user") 

        if requester not in store.list_users():
             raise UserNotFoundError("Unknown user: %s" % requester)
             
        groups = store.list_groups()
             
        return _make_success({"groups": groups})

    except ChatError as error:
        return _make_error(error)

def handle_send_file_begin(raw_args, store):
    """
    Handle the SEND_FILE_BEGIN operation.

    Validates file metadata (name, size, limits) and creates a new file
    session in the store. Initializes an in-memory buffer for the incoming data.

    Raises:
        BadRequestError if missing file id or invalid file size
        TooLargeError  if file size is too large
    """
    try:
        args = _require_args_dict(raw_args)

        file_id = args.get("file_id")
        sender = _require_username_field(args, "from")
        recipient = _require_username_field(args, "to")
        name = args.get("name", "file")
        total_bytes = args.get("total_bytes")
        chunk_bytes = args.get("chunk_bytes")

        if not file_id or not isinstance(file_id, str):
            raise BadRequestError("Missing file_id")
        if not isinstance(total_bytes, int) or total_bytes <= 0:
            raise BadRequestError("Invalid file size")

        if total_bytes > MAX_FILE_SIZE:
            raise TooLargeError("File is too large")

        store.create_file_session(
            file_id, sender, recipient, name, total_bytes, chunk_bytes
        )

        with FILE_BUFFERS_LOCK:
            FILE_BUFFERS[file_id] = b""

        return _make_success({"file_id": file_id})

    except (ChatError, GroupNotFoundError) as error:
        return _make_error(error)


def handle_file_chunk(raw_args, store):
    """
    Handling FILE_CHUNK operation.

    Receives a single chunk of file data (base64 encoded).
    Decodes the data, adds it to the server's memory buffer for this file,
    and updates the progress counter in the buffer.
    """
    try:
        args = _require_args_dict(raw_args)
        file_id = args.get("file_id")
        data_b64 = args.get("data_b64") 

        if not file_id or not data_b64:
            raise BadRequestError("Missing file_id or data")

        session = store.get_file_session(file_id)
        if session.get("state") != "active":
            raise StateError("File transfer is not active")

        try:
            chunk_data = base64.b64decode(data_b64)
        except Exception:
            raise BadRequestError("Invalid data format")

        with FILE_BUFFERS_LOCK:
            if file_id not in FILE_BUFFERS:
                raise StateError("Buffer not found ")
            
            FILE_BUFFERS[file_id] += chunk_data
            current_size = len(FILE_BUFFERS[file_id])

        if current_size > session["total_bytes"]:
            store.mark_file_aborted(file_id)
            raise TooLargeError("Received too much data!")

        store.update_file_received_bytes(file_id, len(chunk_data))

        return _make_success({"file_id": file_id})

    except ChatError as error:
        return _make_error(error)


def handle_send_file_commit(raw_args, store):
    """
    Handle the SEND_FILE_COMMIT operation.

    Verifies that the file transfer is complete (received bytes match total bytes).
    Saves the file content to disk, marks the session as committed, and
    enqueues a file notice message for the recipient .
    """
    try:
        args = _require_args_dict(raw_args)
        file_id = args.get("file_id")

        session = store.get_file_session(file_id)
        if session["received_bytes"] != session["total_bytes"]:
            raise StateError("File upload incomplete")

        file_content_bytes = b""
        with FILE_BUFFERS_LOCK:
            if file_id in FILE_BUFFERS:
                file_content_bytes = FILE_BUFFERS[file_id] 
                FILE_BUFFERS.pop(file_id) 

        if not os.path.exists(SERVER_FILES_DIR):
            os.makedirs(SERVER_FILES_DIR)
            
        file_path_on_server = os.path.join(SERVER_FILES_DIR, file_id)
        
        with open(file_path_on_server, "wb") as f:
            f.write(file_content_bytes)

        store.mark_file_committed(file_id)
        
        sender = session["from"]
        recipient = session["to"]
        name = session["name"]
        size = session["total_bytes"]

        if recipient in store.list_users():
            store.enqueue_file_notice(sender, recipient, file_id, name, size)
        
        elif recipient in store.list_groups():
            members = store.get_group_members(recipient)
            for member in members:
                store.enqueue_file_notice(sender, member, file_id, name, size)

        return _make_success({"file_id": file_id, "status": "committed"})

    except ChatError as error:
        return _make_error(error)


def handle_send_file_abort(raw_args, store):
    """
    Handle the SEND_FILE_ABORT operation.

    Cleans up any in-memory data buffers associated with the file_id and marks
    the file session as aborted in the store. This prevents further chunks from
    being processed for this session.
    """
    try:
        args = _require_args_dict(raw_args)
        file_id = args.get("file_id")

        with FILE_BUFFERS_LOCK:
            if file_id in FILE_BUFFERS:
                FILE_BUFFERS.pop(file_id)

        store.mark_file_aborted(file_id)
        return _make_success({"status": "aborted"})

    except ChatError as error:
        return _make_success({"status": "aborted (with error)"})

# Map protocol operation names to handler functions.

def handle_download_file(raw_args, store):
    """
    Read file from disk, send to client, and delete from server.
    """
    try:
        args = _require_args_dict(raw_args)
        file_id = args.get("file_id")
        
        file_path = os.path.join(SERVER_FILES_DIR, file_id)

        if not os.path.exists(file_path):
            raise BadRequestError("File not found on server")

        with open(file_path, "rb") as f:
            file_data = f.read()

        data_b64 = base64.b64encode(file_data).decode('utf-8')

        os.remove(file_path)

        return _make_success({"file_id": file_id, "data_b64": data_b64})

    except Exception as error:
        return _make_error(error)

OPERATION_TO_HANDLER = {
    OP_REGISTER:         handle_register,
    OP_LIST:             handle_list,
    OP_SEND:             handle_send,
    OP_FETCH:            handle_fetch,
    OP_ACK:              handle_ack,
    OP_CREATE_GROUP:     handle_create_group,
    OP_SEND_GROUP:       handle_send_group,
    OP_LIST_GROUPS:       handle_list_groups,
    OP_SEND_FILE_BEGIN:  handle_send_file_begin,
    OP_FILE_CHUNK:       handle_file_chunk,
    OP_SEND_FILE_COMMIT: handle_send_file_commit,
    OP_SEND_FILE_ABORT:  handle_send_file_abort,
    OP_DOWNLOAD_FILE:    handle_download_file,
}


def dispatch_operation(operation_name, raw_args, store):
    """
    Dispatch a request to the correct handler based on the
    protocol operation name.


    Raises:
        BadRequestError if the operation is unknown.
    """
    if operation_name not in OPERATION_TO_HANDLER:
        raise BadRequestError("Unknown operation: %s" % operation_name)

    handler_function = OPERATION_TO_HANDLER[operation_name]
    return handler_function(raw_args, store)