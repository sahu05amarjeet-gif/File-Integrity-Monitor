import time
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from threading import Timer


class SentinelHandler(FileSystemEventHandler):
    def __init__(self):
        super().__init__()
        self.timers = {}
    def on_created(self, event):
        if event.is_directory:
            return
        print(f"File created: {event.src_path}")

    def on_modified(self, event):
        if event.is_directory:
            return
        print(f"File modified: {event.src_path}")
        self.debounce_file(event.src_path) #Passing the modified file path

    def on_deleted(self, event):
        if event.is_directory:
            return
        print(f"File deleted: {event.src_path}")

    def on_moved(self, event):
        if event.is_directory:
            return
        print("Old Path: ", event.src_path)
        print("New Path: ", event.dest_path)

    def debounce_file(self, path):
        if path in self.timers: #If the path is in the dictionary that means it has been modified so reset the counter
            self.timers[path].cancel() #Resetting the counter
        freshTimer = Timer(1.0, lambda: self.calculate_after_delay(path, freshTimer)) #Creating the count again from 0
        # () immediately calls the function
        # the comma after target_path. That's what makes it a single-element tuple.
        self.timers[path] = freshTimer #Assigning the new timer to the value of the path
        freshTimer.start()
    def calculate_after_delay(self, path, timer):
        print(f"File ready to hash: {path}")
        if self.timers[path] is timer:
            self.timers.pop(path, None) #Removes the entry which has been exceeded the 1.0 seconds



target_path = input("Enter the path: ").strip()  # Takes the user input
observer = Observer()  # Observer object which starts file observing
handler = SentinelHandler()  # Handles the changes made on OS which was detected by observer
observer.schedule(handler, path=target_path, recursive=True)  # Schedule the handling on the path with recursive file monitoring
observer.start()  # Starts the observing in the background but returns immediately
try:
    while True:  # used to prevent immediate return condition and keep the thread alive without hitting 100% CPU
        time.sleep(1)
except KeyboardInterrupt:
    observer.stop()  # Stops the background process once we do CTRL+C

observer.join()  # Waits for background process to stop then cleanly exists the thread
