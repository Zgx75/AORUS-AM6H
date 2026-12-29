"""One-shot demo. Server lifetime follows the command."""
from assistant import main
from server import server

if __name__ == "__main__":
    with server():
        main()
