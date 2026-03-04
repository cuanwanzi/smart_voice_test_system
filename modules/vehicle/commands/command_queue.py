"""Queue for vehicle commands."""

class CommandQueue:
    def __init__(self):
        self.queue = []

    def add(self, cmd):
        self.queue.append(cmd)
