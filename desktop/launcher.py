"""PyInstaller entry point for the local LearnMate desktop API."""

from learnmate.app import serve


if __name__ == "__main__":
    serve()
