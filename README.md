# TCP Chat & File Messenger
A multi-threaded TCP messaging system implemented in Python. It supports real-time text messaging, group chats, and chunked file transfers.

## Features
- **Multi-threaded Server:** Handles multiple concurrent client connections.
- **Group Chat:** Create groups, manage members, and broadcast messages.
- **Chunked File Transfer:** Reliable file transfer using base64-encoded chunks.
- **Custom Protocol:** JSON-based communication over TCP with length-prefix framing.

## How to Run

### Server
1. Navigate to the `messnger server` directory.
2. Run the server:
   ```bash
   python3 main.py
