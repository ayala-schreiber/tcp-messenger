#!/usr/bin/env python3
"""
main.py — entry point for the tcp_chat client.

   Parse command line arguments (server host/port, username)
   Create a Transport and ClientAPI
   Register the user on the server (REGISTER)
   Present a simple text menu


   Call the appropriate ClientAPI methods for each menu option.
   Handle and display errors in a basic, defensive way.
"""

import argparse
import sys
import os

from api import ClientAPI
from errors import (
    NetworkError,
    ChatError, ProtocolError,
)


def parse_command_line_arguments():
    """
    Parse command-line arguments for the client.

    Supported options:
        --host   server hostname or IP (default: 127.0.0.1)
        --port   server TCP port (default: 5555)
        --debug  enable debug logging to stderr
    """
    parser = argparse.ArgumentParser(description="tcp_chat client")

    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="server hostname or IP address (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=5555,
        help="server TCP port (default: 5555)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="enable debug logging to stderr",
    )

    return parser.parse_args()



def log_network_error(error):
    """
    Print a short message for a NetworkError.
    """
    print("Network error:", str(error))


def print_menu():
    """
    Print the main menu options.
    """
    print("\n")
    print("=== tcp_chat client ===")
    print("1) List users")
    print("2) Send text message")
    print("3) Fetch messages")
    print("4) Create group ")
    print("5) Send group text message ")
    print("6) Send file ")
    print("7) List groups")
    print("8) Quit")
    print("\n")


def perform_registration(api):
    while True:
        username = input("Enter desired username: ").strip()
        if not username:
            print("Username cannot be empty.")
            continue

        try:
            response = api.register(username)
        except NetworkError as error:
            log_network_error(error)
            print("Could not contact the server. Please try again.")
            continue
        except ProtocolError as error:
            print("Protocol error during registration:", error)
            continue

        if not isinstance(response, dict):
            print("Invalid response from server during registration.")
            continue

        if response.get("ok"):
            data = response.get("data", {})
            normalized = data.get("username", username)
            print("Registered as:", normalized)
            return normalized

        error_info = response.get("error", {})
        print("Registration failed:", error_info.get("msg", "Unknown error"))


def handle_list_users(api, current_username):
    """
    Menu handler: ask server for list of users and display them.
    """
    try:
        response = api.list_users(current_username)
    except NetworkError as error:
        log_network_error(error)
        return

    if not response.get("ok"):
        error_info = response.get("error", {})
        code = error_info.get("code", "?")
        msg = error_info.get("msg", "unknown error")
        print("LIST failed: [%s] %s" % (code, msg))
        return

    data = response.get("data", {})
    users = data.get("users", [])

    print("Registered users:")
    if not users:
        print("  (none)")
    else:
        for name in users:
            print("  -", name)

def handle_list_groups(api, current_username):
    """
    Menu handler: ask server for list of groups and display them.
    """
    try:
        response = api.list_groups(current_username)
    except NetworkError as error:
        log_network_error(error)
        return

    if not response.get("ok"):
        error_info = response.get("error", {})
        code = error_info.get("code", "?")
        msg = error_info.get("msg", "unknown error")
        print("LIST_GROUPS failed: [%s] %s" % (code, msg))
        return

    data = response.get("data", {})
    groups = data.get("groups", [])

    print("Existing Groups:")
    if not groups:
        print("  (none)")
    else:
        for name in groups:
            print("  -", name)

def handle_send_text(api, current_username):
    """
    Send a multi-line text message.
    Input ends when the user sends EOF:
        - Windows: Ctrl+Z then Enter
        - Linux/macOS: Ctrl+D
    """
    recipient = input("Send message to (username): ").strip()
    if not recipient:
        print("Recipient username cannot be empty.")
        return

    print("Enter your message (end with EOF: Ctrl+Z then Enter on Windows):")
    print("---------------------------------------------------------------")

    lines = []
    try:
        while True:
            line = input()
            lines.append(line)
    except EOFError:
        # User ended input — this is expected
        pass

    print("---------------------------------------------------------------")

    # Join lines exactly as typed, preserving all newlines
    text = "\n".join(lines)

    if text.strip() == "":
        print("Cannot send an empty message.")
        return

    try:
        response = api.send_text(current_username, recipient, text)
    except NetworkError as error:
        log_network_error(error)
        return
    except ProtocolError as error:
        print("Protocol error while sending message:", error)
        return

    if not isinstance(response, dict):
        print("Invalid response from server.")
        return

    if not response.get("ok"):
        error_info = response.get("error", {})
        msg = error_info.get("msg", "Unknown error")
        print("Error sending message:", msg)
        return

    data = response.get("data", {})
    message_id = data.get("id")
    if message_id is not None:
        print("Message sent. Server assigned ID:", message_id)
    else:
        print("Message sent.")


def handle_fetch_messages(api, current_username):
    """
    Fetch messages and auto-download files to my_downloads folder.
    """
    try:
        response = api.fetch(current_username)
    except NetworkError as error:
        print("Network error:", error)
        return

    if not response.get("ok"):
        print("No messages.")
        return

    data = response.get("data", {})
    messages = data.get("messages", [])

    if not messages:
        print("No pending messages.")
        return

    print("\n=== INBOX ===")
    
    if not os.path.exists("my_downloads"):
        os.makedirs("my_downloads")

    for message in messages:
        sender = message.get("from", "?")
        msg_type = message.get("type")
        text = message.get("text")
        
        print("-" * 30)
        print(f"From:      {sender}")

        if msg_type == "text":
            from_group = message.get("from_group")
            if from_group:
                print(f"*** GROUP: {from_group} ***")
                print(f"Message:   {text}")
            else:
                print(f"Content:   {text}")

        elif msg_type == "file":
            file_name = message.get("name", "unknown")
            file_id = message.get("file_id")
            file_size = message.get("size", 0)
            
            print("Type:       FILE")
            print(f"File Name:  {file_name}")
            print(f"Size:       {file_size}")
            
            save_path = os.path.join("my_downloads", file_name)
            print(f"Auto-downloading to: {save_path}")
            
            res = api.download_file(file_id, save_path)
            
            if res.get("ok"):
                print("File saved successfully.")
            else:
                print("Download failed.")
            
    print("-" * 30)

    message_ids = [m.get("id") for m in messages if "id" in m]
    if message_ids:
        try:
            api.ack(current_username, message_ids)
        except NetworkError:
            pass

def handle_create_group(api, current_username):
    """
    Prompts the user for a new group name and a list of members.

    Validates the input locally, calls ClientAPI.create_group() to register the
    group on the server, and reports the final result to the user.
    """
    group_name = input("Group name: ").strip()
    if not group_name:
        print("Group name must not be empty.")
        return

    raw_members = input("Group members (comma-separated usernames): ").strip()
    if not raw_members:
        print("You must provide at least one member.")
        return

    member_usernames = [name.strip() for name in raw_members.split(",") if name.strip()]

    if not member_usernames:
        print("You must provide at least one valid member name.")
        return

    try:
        response = api.create_group(current_username, group_name, member_usernames)
    except NetworkError as error:
        log_network_error(error)
        return

    if response.get("ok"):
        data = response.get("data", {})
        created = data.get("group", group_name)
        print("Group created ( response):", created)
    else:
        error_info = response.get("error", {})
        code = error_info.get("code", "?")
        msg = error_info.get("msg", "unknown error")
        print("CREATE_GROUP returned error: [%s] %s" % (code, msg))


def handle_send_group_message(api, current_username):
    """
   Prompts the user for a target group name and the message text.

    Calls ClientAPI.send_group_text() to deliver the message to all members
    of the specified group and reports the result to the user.
    """
    group_name = input("Send group message to (group name): ").strip()
    if not group_name:
        print("Group name must not be empty.")
        return

    text = input("Message text: ")
    if text == "":
        print("Message text must not be empty.")
        return

    try:
        response = api.send_group_text(current_username, group_name, text)
    except NetworkError as error:
        log_network_error(error)
        return

    if response.get("ok"):
        data = response.get("data", {})
        delivered_to = data.get("delivered_to", [])
        if delivered_to:
            print("Message sent. Delivered to:", ", ".join(delivered_to))
        else:
            print("Message sent.")
    else:
        error_info = response.get("error", {})
        code = error_info.get("code", "?")
        msg = error_info.get("msg", "unknown error")
        print("SEND_GROUP returned error: [%s] %s" % (code, msg))


def handle_send_file(api, current_username):
    """
    Prompts the user for a recipient and a local file path.

    Performs local checks (e.g., file path exists), calls ClientAPI.send_file()
    to initiate the transfer, and displays the success or failure message.
    """    
    recipient = input("Send file to (username): ").strip()
    
    if not recipient:
        print("Error: You must write a username.")
        return

    print("Tip: You can drag and drop the file here.")
    file_path = input("Enter path to file: ").strip()
    
    file_path = file_path.strip('"')
    
    if not file_path:
        print("Error: You must provide a file path.")
        return

    print(f"Sending file to {recipient}...")

    try:
        response = api.send_file(current_username, recipient, file_path)
        
    except ChatError as error:
        print("Error sending file:", str(error))
        return

    if response["ok"] == True:
        print("\n>>> SUCCESS: File sent! <<<")
    else:
        error_info = response.get("error", {})
        message = error_info.get("msg", "Unknown error")
        
        print("\n*** FAILED ***")
        print("Reason:", message)


def main():
    """
    Main entry point.
    """
    args = parse_command_line_arguments()

    api = ClientAPI(host=args.host, port=args.port)
    api.debug = args.debug

    current_username = perform_registration(api)

    while True:
        print_menu()
        print("Logged in as:", current_username)
        choice = input("? ").strip()

        if choice == "1":
            handle_list_users(api, current_username)
        elif choice == "2":
            handle_send_text(api, current_username)
        elif choice == "3":
            handle_fetch_messages(api, current_username)
        elif choice == "4":
            handle_create_group(api, current_username)
        elif choice == "5":
            handle_send_group_message(api, current_username)
        elif choice == "6":
            handle_send_file(api, current_username)
        elif choice == "7":
            handle_list_groups(api, current_username)
        elif choice == "8":
            print("Goodbye.")
            break
        else:
            print("Invalid choice, please try again.")


if __name__ == "__main__":
    main()
