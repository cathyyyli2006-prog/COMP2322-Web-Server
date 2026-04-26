import socket
import threading
import os
import time
from datetime import datetime

# Path to the log file that records all client requests
LOG_FILE = "server_log.txt"

def write_log(client_ip, request_file, response_type):
    """Write a single request record to the log file."""
    access_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(LOG_FILE, "a") as f:
        f.write(f"{client_ip} | {access_time} | {request_file} | {response_type}\n")

def send_response(client_socket, status_code, status_text, body, client_ip, request_file, headers=None, is_body_bytes=False):
    """Build and send an HTTP response, then log the result."""
    response_line = f"HTTP/1.1 {status_code} {status_text}\r\n"
    if headers is None:
        headers = {}

    # Encode body to bytes if it is a plain string
    if not is_body_bytes:
        body = body.encode('utf-8')

    # Set Content-Length header automatically (not needed for 304 which has no body)
    if 'Content-Length' not in headers and status_code != 304:
        headers['Content-Length'] = str(len(body))

    # Assemble header lines
    headers_text = ""
    for k, v in headers.items():
        headers_text += f"{k}: {v}\r\n"

    # Combine status line, headers, blank line, and body into one response
    response = response_line.encode('utf-8') + headers_text.encode('utf-8') + b"\r\n" + body
    client_socket.sendall(response)
    write_log(client_ip, request_file, f"{status_code} {status_text}")

def handle_client(client_socket, client_address):
    """Handle all HTTP requests from a single client connection."""
    client_ip = client_address[0]
    # Set a timeout so idle keep-alive connections are eventually closed
    client_socket.settimeout(10.0)
    try:
        while True:
            # Read the raw request data until the header section ends (\r\n\r\n)
            request_data = b""
            while b"\r\n\r\n" not in request_data:
                try:
                    chunk = client_socket.recv(4096)
                    if not chunk:
                        break
                    request_data += chunk
                except socket.timeout:
                    break

            if not request_data:
                break

            # Decode and split the request into individual lines
            request_text = request_data.decode('utf-8', errors='ignore')
            headers_part = request_text.split('\r\n\r\n')[0]
            lines = headers_part.split('\r\n')
            if not lines or not lines[0]:
                break

            # Parse the request line: METHOD PATH HTTP/VERSION
            request_line = lines[0].split()
            if len(request_line) < 3:
                # Malformed request line — return 400 Bad Request
                send_response(client_socket, 400, "Bad Request", "400 Bad Request", client_ip, "")
                break

            method, path, version = request_line

            # Validate the HTTP version format
            if not version.startswith("HTTP/"):
                send_response(client_socket, 400, "Bad Request", "400 Bad Request", client_ip, path)
                break

            # Only GET and HEAD are supported; anything else is a bad request
            if method not in ['GET', 'HEAD']:
                send_response(client_socket, 400, "Bad Request", "400 Bad Request", client_ip, path)
                break

            # Parse request headers into a dictionary
            headers = {}
            for line in lines[1:]:
                if line == '':
                    break
                parts = line.split(':', 1)
                if len(parts) == 2:
                    headers[parts[0].strip()] = parts[1].strip()

            # Default root path to index.html
            if path == '/':
                path = '/index.html'

            filepath = '.' + path

            # Check whether the file exists
            if not os.path.exists(filepath):
                send_response(client_socket, 404, "File Not Found", "404 File Not Found", client_ip, path)
            # Check whether the server has read permission for the file
            elif not os.access(filepath, os.R_OK):
                send_response(client_socket, 403, "Forbidden", "403 Forbidden", client_ip, path)
            else:
                # Get the file's last modification time and format it as an HTTP date
                last_modified_time = os.path.getmtime(filepath)
                last_modified_str = time.strftime('%a, %d %b %Y %H:%M:%S GMT', time.gmtime(last_modified_time))

                # Handle the If-Modified-Since header for conditional GET (304 Not Modified)
                if_modified_since = headers.get('If-Modified-Since')
                if if_modified_since:
                    try:
                        since_time = time.strptime(if_modified_since, '%a, %d %b %Y %H:%M:%S GMT')
                        if time.gmtime(last_modified_time) <= since_time:
                            # File has not changed — respond with 304 and no body
                            send_response(client_socket, 304, "Not Modified", "", client_ip, path, headers={'Last-Modified': last_modified_str})
                            continue
                    except ValueError:
                        pass

                try:
                    # Read the file in binary mode so both text and image files are handled correctly
                    with open(filepath, 'rb') as f:
                        file_content = f.read()

                    # Determine the Content-Type based on the file extension
                    content_type = "application/octet-stream"
                    if filepath.endswith('.html') or filepath.endswith('.txt'):
                        content_type = "text/html" if filepath.endswith('.html') else "text/plain"
                    elif filepath.endswith('.jpg') or filepath.endswith('.jpeg'):
                        content_type = "image/jpeg"
                    elif filepath.endswith('.png'):
                        content_type = "image/png"

                    res_headers = {
                        'Content-Type': content_type,
                        'Last-Modified': last_modified_str
                    }

                    # Determine connection persistence:
                    # HTTP/1.1 defaults to keep-alive; HTTP/1.0 defaults to close
                    connection_header = headers.get('Connection', '').lower()
                    if version == 'HTTP/1.1':
                        is_keep_alive = (connection_header != 'close')
                    else:
                        is_keep_alive = (connection_header == 'keep-alive')

                    if is_keep_alive:
                        res_headers['Connection'] = 'keep-alive'
                        res_headers['Keep-Alive'] = 'timeout=10, max=100'
                    else:
                        res_headers['Connection'] = 'close'

                    # For GET send the file body; for HEAD send an empty body
                    send_response(client_socket, 200, "OK", file_content if method == 'GET' else b"", client_ip, path, res_headers, is_body_bytes=True)

                    # Close the connection after the response if not persistent
                    if not is_keep_alive:
                        break
                except Exception:
                    send_response(client_socket, 403, "Forbidden", "403 Forbidden", client_ip, path)
                    break
    except Exception:
        pass
    finally:
        client_socket.close()

def start_server(host='127.0.0.1', port=8080):
    """Start the multi-threaded HTTP server and listen for connections."""
    server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    # Allow immediate reuse of the port after restart
    server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_socket.bind((host, port))
    server_socket.listen(100)
    print(f"Server is running on http://{host}:{port}")

    try:
        while True:
            # Accept a new client connection and spawn a dedicated thread for it
            client_socket, client_address = server_socket.accept()
            client_thread = threading.Thread(target=handle_client, args=(client_socket, client_address))
            client_thread.daemon = True
            client_thread.start()
    except KeyboardInterrupt:
        print("\nServer is shutting down.")
    finally:
        server_socket.close()

if __name__ == "__main__":
    start_server()
