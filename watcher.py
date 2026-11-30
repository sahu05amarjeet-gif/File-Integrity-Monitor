import time
from xml.sax import handler

from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from threading import Timer, Lock
from monitor import calculate_hash, folderScan
from pathlib import Path

class SentinelHandler(FileSystemEventHandler):
    def __init__(self):
        super().__init__()
        self.timers = {}
        self.lock = Lock()
        self.folder_path = Path(target_path).resolve() #Converted the absolute path to the relative path, to match the folderScan() format
        self.current_hashes = {}
        self.excluded_extension = []
    def isExcluded(self, path):
        if Path(path).suffix.lower() in self.excluded_extension:
            return True #If the extension is excluded
        return False #If the extension is not excluded
    def on_created(self, event):
        if event.is_directory:
            return
        print(f"File created: {event.src_path}")
        if self.isExcluded(event.src_path):
            return
        self.debounce_file(event.src_path)

    def on_modified(self, event):
        if event.is_directory:
            return
        print(f"File modified: {event.src_path}")
        if self.isExcluded(event.src_path):
            return
        self.debounce_file(event.src_path) #Passing the modified file path


    def on_deleted(self, event): #Performs cleanup operation
        if event.is_directory:
            return
        print(f"File deleted: {event.src_path}")
        with self.lock:
            if event.src_path in self.timers: #Checks if the path exists in the timer if yes then cancel the timer and remove it
                self.timers[event.src_path].cancel()
            self.timers.pop(event.src_path, None) #Removes the entry from the dictionary

            rel_path = str(Path(event.src_path).relative_to(self.folder_path)) #Converts the files absolute path to relative path
            if rel_path in self.current_hashes: #Checks if the relative path is in the current Hashes if yes pop it safely
                self.current_hashes.pop(rel_path, None)

    def on_moved(self, event):
        if event.is_directory:
            return
        print("Old Path: ", event.src_path)
        print("New Path: ", event.dest_path)
        with self.lock:
            if event.src_path in self.timers: #If the old timer exists in the dict, remove it's entry
                self.timers[event.src_path].cancel()
            self.timers.pop(event.src_path, None)
            rel_path = str(Path(event.src_path).relative_to(self.folder_path)) #Convert old absolute path to relative path
            if rel_path in self.current_hashes:
                self.current_hashes.pop(rel_path)
            if self.isExcluded(event.dest_path):
                return
        self.debounce_file(event.dest_path) #Send the new path destination to the debounce

    def debounce_file(self, path):
        with self.lock: #Acquires the lock and releases without any error

            if path in self.timers: #If the path is in the dictionary that means it has been modified so reset the counter
                self.timers[path].cancel() #Cancelling the prev timer and creating a new countdown

            freshTimer = Timer(1.0, lambda: self.calculate_after_delay(path, freshTimer)) #Creating the count again from 0
            # () immediately calls the function
            # the comma after target_path. That's what makes it a single-element tuple.

            self.timers[path] = freshTimer #Assigning the new timer to the value of the path

        #We releases the lock before starting the timer so it's callback can acquire same lock without unncessary waiting
        freshTimer.start()
    def calculate_after_delay(self, path, timer):
        with self.lock:
            if self.timers.get(path) is not timer: #IF my current path timer and previous old timer doesn't match return it
                return
            self.timers.pop(path, None) #Removes the entry which has been exceeded the 1.0 seconds
        try:
            folder_to_rel = Path(path).relative_to(self.folder_path) #Converts the absolute file path relative to folder path
            #Converts the absolute path to the Path object
            calculated_hash = calculate_hash(path) #Calculates the hash value of the file path
            self.current_hashes[str(folder_to_rel)] = calculated_hash
            # We made sure that every relative file can be added to the dictionary and it's hash value with
            #relative file as a key.
            print(f"File ready to hash: {path}\n Hash: {calculated_hash}")
            print(self.current_hashes)
        except FileNotFoundError:
            print(f"File not found : {path}")

# handler = SentinelHandler()
# path = "/home/amar/Documents"
#
# old_timer = Timer(1.0, lambda: None)
# new_timer = Timer(1.0, lambda : None)
#
# handler.timers[path] = new_timer
#
# handler.calculate_after_delay(path, old_timer)
#
# print(handler.timers[path] is new_timer)


target_path = input("Enter the path: ").strip()  # Takes the user input
observer = Observer()  # Observer object which starts file observing
# .update() updates the dictionary... syntax -> destination.update(start)
handler = SentinelHandler()  # Handles the changes made on OS which was detected by observer

new_hashes, skipped_list, excluded_extension = folderScan(target_path)
handler.current_hashes.update(new_hashes) #This populates the initial empty current_hashes with the intial scan results
print(handler.current_hashes)

handler.excluded_extension.extend(excluded_extension) #Appends the excluded extensions to the class, but we used
#extension instead of append so that we can add each of it's element of an existing list

observer.schedule(handler, path=target_path, recursive=True)  # Schedule the handling on the path with recursive file monitoring
observer.start()  # Starts the observing in the background but returns immediately
try:
    while True:  # used to prevent immediate return condition and keep the thread alive without hitting 100% CPU
        time.sleep(1)
except KeyboardInterrupt:
    observer.stop()  # Stops the background process once we do CTRL+C

observer.join()  # Waits for background process to stop then cleanly exists the thread
