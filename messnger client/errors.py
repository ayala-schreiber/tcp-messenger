"""
errors.py error classes  for tcp_chat.



All exceptions derive from ChatError
each exception shows:
 code: numeric error code
 msg:  default message
 to_dict(): JSON format for responses



The client can use error_from_code() or error_from_dict() to
reconstruct the appropriate ChatError subclass.
"""



class ChatError(RuntimeError):
    """
    Base class for all tcp_chat exceptions.

    By default, this represents a general error (code 4900).
    More specific subclasses override the `code` and `msg` attributes.
    """
    code = 4900
    msg = "General chat error"

    def __init__(self, custom_message=None):
        # If a custom message is provided, use it otherwise use the default msg.
        super().__init__(custom_message or self.msg)

    def to_dict(self):
        """
        Represent this error as a JSON dict for responses.

        """
        # str(self) returns the message passed to RuntimeError
        return {"code": self.code, "msg": str(self)}


# 4000 – BAD_REQUEST
class BadRequestError(ChatError):
    """Request is malformed or missing required fields."""
    code = 4000
    msg = "Bad request"


# 4001 – VALIDATION_ERROR
class ValidationError(ChatError):
    """for incorrect data like bad username."""
    code = 4001
    msg = "Validation error"


# 4002 – PROTOCOL_ERROR
class ProtocolError(ChatError):
    """ protocol violation length mismatch, wrong types, etc."""
    code = 4002
    msg = "Protocol error"


# 4003 – NETWORK_ERROR
class NetworkError(ChatError):
    """Network-related failure connection reset, timeout, etc."""
    code = 4003
    msg = "Network error"


# 4004 – STATE_ERROR
class StateError(ChatError):
    """Operation is invalid in the current server state."""
    code = 4004
    msg = "Invalid state for this operation"


# 4005 – USERNAME_TAKEN
class UsernameTakenError(ChatError):
    """Username already exists or used as group name."""
    code = 4005
    msg = "Username is unbelievable "


# 4006 – USER_NOT_FOUND
class UserNotFoundError(ChatError):
    """Requested user does not exist."""
    code = 4006
    msg = "User not found"


# 4007 – GROUP_NOT_FOUND
class GroupNotFoundError(ChatError):
    """Requested group does not exist."""
    code = 4007
    msg = "Group not found"


# 4008 – GROUP_EXISTS
class GroupExistsError(ChatError):
    """Group name already exists."""
    code = 4008
    msg = "Group already exists"


# 4009 – NAME_CONFLICT
class NameConflictError(ChatError):
    """
    Name conflicts with an existing user or group.
    (e.g. trying to create a group with a username that already exists.)
    """
    code = 4009
    msg = "Name conflict"


# 4010 – TOO_LARGE
class TooLargeError(ChatError):
    """
    Payload exceeds allowed limits:
     text exceeding MAX_FRAME_SIZE, or
     file exceeding MAX_FILE_SIZE, or
     chunk exceeding DEFAULT_FILE_CHUNK_BYTES.
    """
    code = 4010
    msg = "Payload too large"


# 4011 – PERMISSION_DENIED
class PermissionDeniedError(ChatError):
    """User is not allowed to perform this action."""
    code = 4011
    msg = "Permission denied"


# 4012 – QUEUE_EMPTY
class QueueEmptyError(ChatError):
    """No messages available for FETCH ."""
    code = 4012
    msg = "No messages in queue"


# 4500 – NOT_IMPLEMENTED
class NotImplementedYetError(ChatError):
    """Feature exists in the protocol but is not implemented yet."""
    code = 4500
    msg = "Feature not implemented yet"



# Mapping from numeric code to concrete error class.
ERROR_CODE_TO_CLASS = {                                   #  codes:
    BadRequestError.code:          BadRequestError,        # 4000
    ValidationError.code:          ValidationError,        # 4001
    ProtocolError.code:            ProtocolError,          # 4002
    NetworkError.code:             NetworkError,           # 4003
    StateError.code:               StateError,             # 4004
    UsernameTakenError.code:       UsernameTakenError,     # 4005
    UserNotFoundError.code:        UserNotFoundError,      # 4006
    GroupNotFoundError.code:       GroupNotFoundError,     # 4007
    GroupExistsError.code:         GroupExistsError,       # 4008
    NameConflictError.code:        NameConflictError,      # 4009
    TooLargeError.code:            TooLargeError,          # 4010
    PermissionDeniedError.code:    PermissionDeniedError,  # 4011
    QueueEmptyError.code:          QueueEmptyError,        # 4012
    NotImplementedYetError.code:   NotImplementedYetError, # 4500

}


def error_from_code(error_code, custom_message=None):
    """
    Construct the appropriate ChatError subclass by numeric code.

    If the code is unknown, returns a generic ChatError (code 4900).
    """
    error_class = ERROR_CODE_TO_CLASS.get(error_code, ChatError)
    return error_class(custom_message)


def error_from_dict(error_dict):
    """
    Construct a ChatError (or subclass) from a JSON error object.


    If it is invalid, returns a generic ChatError with appropriate message.
    """
    if not isinstance(error_dict, dict):
        return ChatError("Invalid error payload")

    code = error_dict.get("code")
    msg = error_dict.get("msg")

    # If code is missing or not an int, treat as generic.
    if not isinstance(code, int):
        return ChatError(msg or None)

    return error_from_code(code, custom_message=msg)
