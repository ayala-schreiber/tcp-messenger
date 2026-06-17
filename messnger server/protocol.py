"""
protocol.py —  protocol constants and helpers for tcp_chat



 defines:
 Operation names
 Size limits
 Naming rules for users and groups
 Timeouts
 Simple validation helpers


"""


# Framing and size limits


# Max size for single JSON frame (bytes)
MAX_FRAME_SIZE = 4 * 1024 * 1024  # 4 MiB

# Max size for text message
MAX_TEXT_SIZE = MAX_FRAME_SIZE

# File transfer limits
DEFAULT_FILE_CHUNK_BYTES = 512 * 1024          # 512 KiB per raw chunk
MAX_FILE_SIZE = 128 * 1024 * 1024              # 128 MiB per file



# Timeouts (seconds)
TIMEOUT_SECONDS = 5.0





#  maximum length of name 255 characters
MAX_NAME_LENGTH = 255


def is_ascii_name_valid(name):
    """
    Return True if 'name' is a valid user or group name according to the rules:
     name is a str
     length between 1 and MAX_NAME_LENGTH
     all characters are ASCII
     characters are not only whitespace
    """
    if not isinstance(name, str):
        return False

# if name is zero length or too big or only whitespace return false
    if len(name) == 0 or len(name) > MAX_NAME_LENGTH or name.strip() == "":
        return False

    try:
        # Will raise UnicodeEncodeError if non-ASCII characters are present.
        name.encode("ascii")
    except UnicodeEncodeError:
        return False

    return True


def normalize_name(raw_name):
    """
    Normalize a user or group name before validation or storage.

    strip leading and trailing whitespace

    """
    if not isinstance(raw_name, str):
        return raw_name
    return raw_name.strip()



# Operation names


# Core text chat operations
OP_REGISTER = "REGISTER"
OP_LIST = "LIST"
OP_SEND = "SEND"
OP_FETCH = "FETCH"
OP_ACK = "ACK"

# Group-related operations
OP_CREATE_GROUP = "CREATE_GROUP"
OP_SEND_GROUP = "SEND_GROUP"
OP_LIST_GROUPS = "LIST_GROUPS"
# File transfer operations (chunked)
OP_SEND_FILE_BEGIN = "SEND_FILE_BEGIN"
OP_FILE_CHUNK = "FILE_CHUNK"
OP_SEND_FILE_COMMIT = "SEND_FILE_COMMIT"
OP_SEND_FILE_ABORT = "SEND_FILE_ABORT"
OP_DOWNLOAD_FILE = "DOWNLOAD_FILE"

# Sets/groupings


CORE_OPERATIONS = {
    OP_REGISTER,
    OP_LIST,
    OP_SEND,
    OP_FETCH,
    OP_ACK,
}

GROUP_OPERATIONS = {
    OP_CREATE_GROUP,
    OP_SEND_GROUP,
    OP_LIST_GROUPS
}

FILE_OPERATIONS = {
    OP_SEND_FILE_BEGIN,
    OP_FILE_CHUNK,
    OP_SEND_FILE_COMMIT,
    OP_SEND_FILE_ABORT,
    OP_DOWNLOAD_FILE,
}

ALL_KNOWN_OPERATIONS = (
    CORE_OPERATIONS
    .union(GROUP_OPERATIONS)
    .union(FILE_OPERATIONS)
)



# Message kinds


# Stored messages returned by FETCH should use these kinds.
KIND_TEXT = "text"
KIND_FILE = "file"


def is_known_operation(operation_name):
    """
    Return True if 'operation_name' is one of the defined protocol operations.
    """
    return operation_name in ALL_KNOWN_OPERATIONS
