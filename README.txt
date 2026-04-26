Compilation and Execution Instructions:

Since this program is developed in Python, it does not require a separate compilation step. You can run the program directly.

1. Ensure you have Python 3 installed on your system.
2. Place the "server.py" file in your desired working directory.
3. Open your terminal or command prompt and navigate to the directory where "server.py" is located.
4. Add some test files in the directory (e.g., index.html, test.jpg, test.txt) to test the GET and HEAD requests.
5. Run the server using the following command:
   python3 server.py
6. The server will start running on http://127.0.0.1:8080.
7. Open a web browser or use curl to test the server:
   - http://127.0.0.1:8080/index.html
   - http://127.0.0.1:8080/test.jpg
8. Press Ctrl+C in the terminal to gracefully shut down the server. The client logs will be saved in "server_log.txt".
