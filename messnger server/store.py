"""
store.py  in memory storge for tcp_chat server.

This module defines the Store class
it contains:

    users    set of registered usernames
    groups   mapping group_name to a set of member usernames
    queues   mapping username to a list of message dicts
    files    mapping file_id to an upload session dict
    next_id  integer counter for assigning message IDs

"""

import threading

from errors import (
    UsernameTakenError,
    UserNotFoundError,
    GroupNotFoundError,
    GroupExistsError,
    NameConflictError,
    QueueEmptyError,
    ValidationError,
    StateError,
)

from protocol import (
    KIND_TEXT,
    KIND_FILE,
    is_ascii_name_valid,
    normalize_name,
)


class Store:
    """
    Shared in memory storge for the tcp_chat server.

    All access to shared state must hold self.lock.
    """

    def __init__(self):
        # Set of registered usernames
        self.users = set()

        # Mapping from group name (str) to a set of member usernames (set of str).
        self.groups = {}

        # Mapping from username (str) to a list of message dicts.

        self.queues = {}

        # Mapping from file_id (str) to upload session metadata dict.

        self.files = {}

        # Next numeric message ID to assign.
        self.next_id = 1

        # Single lock guarding all shared state.
        self.lock = threading.Lock()



    def _allocate_message_id(self):
        """
        Allocate and return a new unique message ID.

        This method must always be called while holding self.lock so that
        message IDs remain unique and in an increased order.

        """
        message_id = self.next_id
        self.next_id += 1
        return message_id

    # User and group management

    def add_user(self, username):
        """
        Register a new user and create an empty message queue.

        Raises:
            ValidationError     if username is invalid.
            UsernameTakenError  if the username already exists as a user.
            NameConflictError   if the name is already used as a group name.
        """

        if not isinstance(username, str):
            raise ValidationError("Username must be a string")

        username = normalize_name(username)

        if not is_ascii_name_valid(username):
            raise ValidationError("Username does not follow protocol rules")

        with self.lock:
            if username in self.users:
                raise UsernameTakenError("Username already exists: %s" % username)

            if username in self.groups:
                raise NameConflictError(
                    "Name already used by an existing group: %s" % username
                )

            self.users.add(username)
            self.queues[username] = []

    def list_users(self):
        """
        Return a sorted list of registered usernames.
        """
        with self.lock:
            return sorted(self.users)

    def add_group(self, group_name, member_usernames):
        """
        Create a new group with the given name and member list.

                Raises: ValidationError     if group_name is invalid, or when members inserted in wrong format

                        UserNotFoundError   if user to add to group does not exist.

        """
        if not isinstance(group_name, str):
            raise ValidationError("Group name must be a string")

        group_name = normalize_name(group_name)

        if not is_ascii_name_valid(group_name):
            raise ValidationError("Group name does not follow protocol rules")

        if not isinstance(member_usernames, (list, set, tuple)):
            raise ValidationError("Group members must be a list, set, or tuple")

        # Normalize and validate each member name
        normalized_members = []
        for name in member_usernames:
            if not isinstance(name, str):
                raise ValidationError("Group member names must be strings")
            normalized = normalize_name(name)
            if not is_ascii_name_valid(normalized):
                raise ValidationError("Invalid group member name: %s" % name)
            normalized_members.append(normalized)

        # check to see if group with this name exists or if there are
        # users with this group name as their username  if there are raise error
        # then check if all members of the group exist if not raise error
        # then if no errors are raised create the group with the given name and the given users as members
        with self.lock:
            if group_name in self.groups:
                raise GroupExistsError("Group already exists: %s" % group_name)

            if group_name in self.users:
                raise NameConflictError(
                    "Group name conflicts with existing username: %s" % group_name
                )

            # Check that all normalized members exist as users
            missing_members = [name for name in normalized_members if name not in self.users]
            if missing_members:
                raise UserNotFoundError(
                    "Unknown group member(s): %s" % ", ".join(missing_members)
                )

            self.groups[group_name] = set(normalized_members)

    def list_groups(self):
        """
        Return a sorted list of existing group names.
        """
        with self.lock:
            return sorted(self.groups.keys())

    def get_group_members(self, group_name):
        """
        Return a sorted list of usernames in the given group.

        Raises:
            GroupNotFoundError if the group does not exist.
        """
        with self.lock:
            members = self.groups.get(group_name)
            if members is None:
                raise GroupNotFoundError("Unknown group: %s" % group_name)
            return sorted(members)


    # Message queue operations (text / file notices)

    def _get_user_queue(self, username):
        """
        Internal helper.
        Caller must already hold self.lock.

        Return the existing message queue for this user.

        Raises:
            UserNotFoundError if the user does not exist.
            StateError        if the queue is somehow missing.
        """
        if username not in self.users:
            raise UserNotFoundError("Unknown user: %s" % username)

        queue = self.queues.get(username)
        if queue is None:
            # This should not happen
            raise StateError("Queue missing for user: %s" % username)

        return queue

    def enqueue_for_user(self, recipient, message_fields):
        """
        Enqueue a message for this recipient.

        Assumes the recipient username has already been validated and that
        message_fields is a dict containing at least a matching "to" field.
        A new integer "id" is assigned before storing.

        Raises:

            ValidationError  ig message_fields is not a dict or doesn't mention a recipient.


        """


        if not isinstance(message_fields, dict):
            raise ValidationError("Message payload must be a dict")



        if message_fields["to"] != recipient:
            raise ValidationError('"to" does not match recipient')

        # store the message for the recipient
        with self.lock:
            queue = self._get_user_queue(recipient)
            message_id = self._allocate_message_id()

            stored_message = dict(message_fields)
            stored_message["id"] = message_id

            queue.append(stored_message)
            return dict(stored_message)



    def enqueue_text(self, sender, recipient, text):
        """
  Enqueue a text message from sender to recipient.
  helps set up the message fields
  assumes the recipient username has already been validated

        The message is stored as a dict with:
            "from" = sender
            "to"   = recipient
            "type" = KIND_TEXT
            "text" = text

        Returns the stored message dict (including the assigned "id").
        """
        if not isinstance(text, str):
            raise ValidationError("Text must be a string")

        message_fields = {
            "from": sender,
            "to": recipient,
            "type": KIND_TEXT,
            "text": text,
        }
        return self.enqueue_for_user(recipient, message_fields)

    def enqueue_file_notice(self, sender, recipient, file_id, name, size):
        """
        enqueue a file messages.

        This does NOT upload any bytes. It just enqueues a message
        that informs the recipient about a file that is available.

        Parameters:
            sender     username of the sender.
            recipient  username of the recipient.
            file_id    ID of the file session.
            name       file name.
            size       total size in bytes (int).



        Raises:
            ValidationError for empty file_id or emtpy file name  or negative size
        """
        if not isinstance(file_id, str) or not file_id:
            raise ValidationError("file_id must be a non-empty string")

        if not isinstance(name, str) or not name:
            raise ValidationError("File name must be a non-empty string")

        if not isinstance(size, int) or size < 0:
            raise ValidationError("File size must be a non negative integer")

        message_fields = {
            "from": sender,
            "to": recipient,
            "type": KIND_FILE,
            "file_id": file_id,
            "name": name,
            "size": size,
        }
        return self.enqueue_for_user(recipient, message_fields)

    def fetch_all(self, username):
        """
        Return a list of all messages queued for the given user.

        Messages are returned as shallow copies of the stored dicts and are
        not removed from the queue. Deletion is performed later by
        delete_ids .

        Raises:
            ValidationError   if username type is wrong.
            UserNotFoundError if the user does not exist.
            QueueEmptyError   if the user has no pending messages.
        """
        if not isinstance(username, str):
            raise ValidationError("Username must be a string")

        username = normalize_name(username)

        with self.lock:
            if username not in self.users:
                raise UserNotFoundError("Unknown user: %s" % username)

            queue = self.queues.get(username)
            if not queue:
                raise QueueEmptyError("No messages for user: %s" % username)

            copied_messages = []
            for message in queue:
                copied_messages.append(dict(message))
            return copied_messages

    def delete_ids(self, username, message_ids):
        """
        Delete messages for 'username' whose 'id' is in message_ids.

        Raises UserNotFoundError if the user does not exist.
        """
        if not isinstance(username, str):
            raise ValidationError("Username must be a string")

        username = normalize_name(username)

        with self.lock:
            if username not in self.users:
                raise UserNotFoundError("Unknown user: %s" % username)

            queue = self.queues.get(username)
            if not queue:
                return 0

            id_set = set(message_ids)
            new_queue = []
            removed_count = 0

            for message in queue:
                message_id = message.get("id")
                if message_id in id_set:
                    removed_count += 1
                    continue
                new_queue.append(message)

            self.queues[username] = new_queue
            return removed_count

    def create_file_session(self, file_id, sender, recipient, name,
                            total_bytes, chunk_bytes):
        """
        Create a new file upload session

        This only creates metadata. It does NOT store any bytes.



        Raises:
            ValidationError   on bad input.
            UserNotFoundError if sender or recipient does not exist.
            StateError        if file_id already exists.
        """
        if not isinstance(file_id, str) or not file_id:
            raise ValidationError("file_id must be a non-empty string")

        if not isinstance(name, str) or not name:
            raise ValidationError("File name must be a non-empty string")

        if not isinstance(total_bytes, int) or total_bytes < 0:
            raise ValidationError("total_bytes must be a non-negative integer")

        if not isinstance(chunk_bytes, int) or chunk_bytes <= 0:
            raise ValidationError("chunk_bytes must be a positive integer")

        with self.lock:
            if sender not in self.users:
                raise UserNotFoundError("Unknown sender: %s" % sender)

            if recipient not in self.users and recipient not in self.groups:
                raise UserNotFoundError("Unknown recipient: %s" % recipient)

            if file_id in self.files:
                raise StateError("File session already exists: %s" % file_id)

            session = {
                "file_id": file_id,
                "from": sender,
                "to": recipient,
                "name": name,
                "total_bytes": total_bytes,
                "chunk_bytes": chunk_bytes,
                "received_bytes": 0,
                "state": "active",
            }

            self.files[file_id] = session
            return dict(session)

    def get_file_session(self, file_id):
        """
        Return a shallow copy of the file session metadata.

        Raises:
            StateError if file_id is unknown.
        """
        with self.lock:
            session = self.files.get(file_id)
            if session is None:
                raise StateError("Unknown file session: %s" % file_id)
            return dict(session)

    def update_file_received_bytes(self, file_id, additional_bytes):
        """
        Increase received_bytes for the given file session.



        Raises:
            ValidationError if additional_bytes is invalid.
            StateError      if file_id is unknown or not active.
            ValidationError if this would exceed total_bytes.
        """
        if not isinstance(additional_bytes, int) or additional_bytes < 0:
            raise ValidationError("additional_bytes must be a non-negative integer")

        with self.lock:
            session = self.files.get(file_id)
            if session is None:
                raise StateError("Unknown file session: %s" % file_id)

            if session.get("state") != "active":
                raise StateError("File session is not active")

            new_value = session["received_bytes"] + additional_bytes
            if new_value > session["total_bytes"]:
                raise ValidationError("Received more bytes than declared total_bytes")

            session["received_bytes"] = new_value

    def mark_file_committed(self, file_id):
        """
        Mark a file session as committed

        Raises:
            StateError if file_id is unknown or not active.
        """
        with self.lock:
            session = self.files.get(file_id)
            if session is None:
                raise StateError("Unknown file session: %s" % file_id)

            if session.get("state") != "active":
                raise StateError("File session is not active")

            session["state"] = "committed"

    def mark_file_aborted(self, file_id):
        """
        Mark a file session as aborted

        Raises:
            StateError if file_id is unknown or not active.
        """
        with self.lock:
            session = self.files.get(file_id)
            if session is None:
                raise StateError("Unknown file session: %s" % file_id)

            if session.get("state") != "active":
                raise StateError("File session is not active")

            session["state"] = "aborted"
