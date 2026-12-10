import json
import logging
import shutil
import sys
import time
import secrets
from contextlib import suppress
from json import JSONDecodeError
from os import WCONTINUED
from xml.sax import handler
import os
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler
from threading import Timer, Lock
from monitor import calculate_hash, folderScan, load_json, update_json, comparison
from pathlib import Path
import hmac



class SentinelHandler(FileSystemEventHandler):
    def __init__(self, targeted_path):
        super().__init__()
        self.timers = {}
        self.lock = Lock()
        self.folder_path = Path(targeted_path).resolve()  # Converted the absolute path to the relative path, to match the folderScan() format
        self.current_hashes = {}
        self.excluded_extension = []
        self.targeted_path = targeted_path

    def isExcluded(self, path):
        if Path(path).suffix.lower() in self.excluded_extension:
            return True  # If the extension is excluded
        return False  # If the extension is not excluded

    def generate_secret_keys(self, key_dir=None):
        if key_dir is None:
            key_dir = Path.home() / ".sentinelfs"  # '~' can't expand on it's own so we use home to locate current user home directory
        key_file = key_dir / "secret.key"  # Create a file inside the path
        if key_file.exists():
            read_file = key_file.read_bytes()  # Read the content as a byte
            if len(read_file) != 32:  # It shouldn't exceed the 32 byte tokens limit
                print("REPORT: INVALID KEY")
                sys.exit()
            return read_file
        else:
            create_new_dir = key_dir  # If not exists then create the path and files again
            create_new_dir.mkdir(parents=True, exist_ok=True)  # parents=True it should have a proper path like for the given path
            key_dir.chmod(0o700)  # Restricts the directory permissions
            secret_code = secrets.token_bytes(32)  # Generate the key
            # Creating flags
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL  # O_EXCL maintains concurrency by avoiding multiple changes at a same time and avoiding Mutlithreading
            try:
                fd = os.open(key_file, flags,0o600)  # Octal permission mask that grants write, read and exe Gives the access only to the owner while giving no access to the other
                with os.fdopen(fd, "wb") as file:  # Open and closes the file safely
                    file.write(secret_code)
                return secret_code
            except FileExistsError:
                #     If suppose another file crashes, we must load the key created by first file
                loaded_file_key = key_file.read_bytes()
                if len(loaded_file_key) != 32:
                    print("REPORT: INVALID KEY")
                    sys.exit()
                return loaded_file_key

    def generate_hmac(self, baseline, secret_key):
        jsonBaseLineString = json.dumps(baseline, sort_keys=True, separators=(",", ":"))  # Converts baseline dict to consistent
        # deterministic JSON string.
        convert_json_string = jsonBaseLineString.encode("utf-8") #converting the string to byte using utf -8 encoding
        convert_secret_key = hmac.new(secret_key, msg=convert_json_string, digestmod="SHA-256")
        generatedHmac =  convert_secret_key.hexdigest() #hexdigest() returns the digest as a hexadecimal string and digest() returns as a raw bytes
        return generatedHmac

    def save_hmac(self, baseline, secret_key, baselinePath=None):
        previouslyGeneratedHmac = self.generate_hmac(baseline, secret_key)
        data = {"hmac" : previouslyGeneratedHmac} #Makes sure that our hmac values are saved like this.
        if baselinePath is None: #If baseline Path is provided it uses that path, if none it defaults to below value
            baselinePath = "baseline_auth.json"
        with open(baselinePath, "w") as file:
            json.dump(data, file, indent=4) #Stores the previously generated hmac values into the json

    def load_hmac(self, baselinePath=None):
        if baselinePath is None:
            baselinePath = "baseline_auth.json"
        with open(baselinePath, "r") as file:
            load_saved_hmac_file = json.load(file)["hmac"] #retrieve the "hmac" value from the file which is the key
        return load_saved_hmac_file

    def verify_the_baseline(self, monitorPath,  baselinePath,  tar_path, new_hash=None, key_dir = None):
        try:
            if monitorPath is None:
                monitorPath = "monitor.json"
            if baselinePath is None:
                baselinePath = "baseline_auth.json"

            if Path(monitorPath).exists() and Path(baselinePath).exists():
                if key_dir is None:
                    key_dir = Path.home() / ".sentinelfs"
                key_file = key_dir / "secret.key"
                if not key_file.exists(): #Checking at the start if the key file exists or not
                    print("ALERT: Key doesnt exists")
                    return False
                else:
                    # #This copies an existing file to another location while preserving the metadata where possible
                    # shutil.copy2(src="monitor.json",dst="monitor.json.bkp") #This contains backup of the previous baseline
                    # #This can be reused once the file corrupts or incompletes, act as a backup.
                    # #Means copy from monitor.json -> monitor.json.bkp
                    # shutil.copy2(src="baseline_auth.json",dst="baseline_auth.json.bkp")

                    retrieveExistingKey = self.generate_secret_keys(key_dir) #Retrieving the key using the key_dir as the value which is None bydefault

                    if len(retrieveExistingKey) != 32: print("Invalid Key Length"); return False
                    load_previous_baseline = load_json(monitorPath) #load the previous baseline
                    loaded_previous_hmac_value = self.load_hmac(baselinePath) #load the previous hmac value
                    #This will help in comparing the new hmac value and the previous hmac value
                    fresh_hmac_value = self.generate_hmac(load_previous_baseline, retrieveExistingKey) #Fresh hmac value
                    comparing_hmac = hmac.compare_digest(loaded_previous_hmac_value, fresh_hmac_value)
                    #If the value doesn't matches return False else True
                    if not comparing_hmac:
                        print("ALERT: BASELINE TAMPERING")
                        return False
                    else:
                        return True

            elif Path(monitorPath).exists() and not Path(baselinePath).exists():
                print("ALERT: BASELINE AUTHENTICATION NOT FOUND")
                return False

            elif not Path(monitorPath).exists() and Path(baselinePath).exists():
                print("INCONSISTENT STATE")
                return False

            else: #If both of the .json doesn't exists then create them.
                monitor_json_succeed = False
                baseline_json_succeed = False
                monitor_path = Path(monitorPath)
                baseline_path = Path(baselinePath)
                monitor_tmp = monitor_path.with_suffix(".json.tmp")
                baseline_path_tmp = baseline_path.with_suffix(".json.tmp")

                try:
                    if new_hash is None:
                        print("SCAN IS REQUIRED")
                        time.sleep(2)
                        print("....")
                        return None
                    received_new_hash_from_initial_scan = new_hash #Get he hashes created on the initial scan by folderScan()
                    # Creating a temp json files

                    baseline_data = {"folder_path" : str(tar_path),
                                    "files" : received_new_hash_from_initial_scan
                                    }
                    with open(monitor_tmp, "w")  as file:
                        json.dump(baseline_data, file, indent=4)

                    secret_key = self.generate_secret_keys(key_dir=key_dir) #Loading the secret key
                    if len(secret_key) != 32: #Check if the retrieved key has the exact length of 32 not less than that.
                        print("Invalid 'Key' length")
                        return False
                    calculated_hmac = self.generate_hmac(baseline=baseline_data, secret_key=secret_key) #Calculate the fresh hmac value
                    hmac_data = {"hmac" : calculated_hmac} #Creating a temp hmac value and storing it in a json file
                    with open(baseline_path_tmp, "w") as file:
                        json.dump(hmac_data, file, indent=4) #Ensure key gen succeed before writing the file

                    #os.replace() -> needs actual file path rather than the dict. I was passing the dict which was incorrect.
                    os.replace(src=monitor_tmp,dst=monitor_path,src_dir_fd=None, dst_dir_fd=None) #Temp replaces the original content to the temp file
                    #Replace original with new baseline
                    monitor_json_succeed = True
                    baseline_json_succeed = False

                    # While maintaining atomicity, if stopped in mid the original file will not be affected. -> File transactional and Atomicity.
                    os.replace(src=baseline_path_tmp,dst=baseline_path,src_dir_fd=None, dst_dir_fd=None)

                    baseline_json_succeed = True
                    monitor_json_succeed = True
                    return True
                except PermissionError:
                    print("Permission was denied")
                    if monitor_json_succeed and not baseline_json_succeed:
                        with suppress(OSError): #Suppresses the error thrown by os.remove()
                            os.remove(monitor_path)
                    sys.exit()
                except OSError:
                    print("File misbehaved")
                    if not monitor_json_succeed and not baseline_json_succeed:
                        pass
                    elif monitor_json_succeed and baseline_json_succeed:
                        pass
                    elif not monitor_json_succeed and baseline_json_succeed:
                        try:
                            os.remove(baseline_path)
                        except OSError as rollback_err:
                            #Throws the error in the cli by converting the values to the string
                            #Why no f-strings? Due to lazy formatting.
                            logging.error("Rollback failed for 'baseline_auth.json': %s", rollback_err)
                            logging.exception("Original file system operation failed")
                    elif monitor_json_succeed and not baseline_json_succeed:
                        try:
                            os.remove(monitor_path) #Removes only the monitor path
                        except OSError as rollback_err:
                            logging.error("Rollback failed for 'monitor.json': %s", rollback_err)
                            logging.exception("Rollback was attempted but failed")
                    sys.exit()
                except KeyboardInterrupt:
                    print("Initialization was interrupted")
                    if monitor_json_succeed and not baseline_json_succeed:
                        with suppress(OSError):
                            os.remove(monitor_path)
                    sys.exit()
                finally:
                    is_cleaned = True
                    for path in (monitor_tmp, baseline_path_tmp):
                        try:
                            os.remove(path)
                        except FileNotFoundError:
                            pass #File deleted or not created
                        except OSError:
                            is_cleaned = False
                            logging.error("Deletion didn't succeed: %s", path)
                    if is_cleaned:
                        print("Clean up completed")

        except json.JSONDecodeError:
            print("Invalid JSON")
            return False
        except KeyError:
            print("KEY is missing")
            return False

    def is_transient_file(self, path):
        fileName = Path(path).name
        transient_suffix = (".kate-swp",)
        transient_prefix = (".goutputstream-",)
        if fileName.endswith(transient_suffix) or fileName.startswith(transient_prefix):
            return True
        return False
    def on_created(self, event):
        if event.is_directory:
            return
        if not self.is_transient_file(event.src_path):
            print(f"File created: {event.src_path}")
            if self.isExcluded(event.src_path):
                return
            self.debounce_file(event.src_path)

    def on_modified(self, event):
        if event.is_directory:
            return
        if not self.is_transient_file(event.src_path):
            print(f"File modified: {event.src_path}")
            if self.isExcluded(event.src_path):
                return
            self.debounce_file(event.src_path) # Passing the modified file path

    def on_deleted(self, event):  # Performs cleanup operation
        if event.is_directory:
            return
        if not self.is_transient_file(event.src_path):
            print(f"File deleted: {event.src_path}")
            with self.lock:
                if event.src_path in self.timers:  # Checks if the path exists in the timer if yes then cancel the timer and remove it
                    self.timers[event.src_path].cancel()
                self.timers.pop(event.src_path, None)  # Removes the entry from the dictionary

                rel_path = str(Path(event.src_path).relative_to(self.folder_path))  # Converts the files absolute path to relative path
                if rel_path in self.current_hashes:  # Checks if the relative path is in the current Hashes if yes pop it safely
                    self.current_hashes.pop(rel_path, None)
    def on_moved(self, event):
        if event.is_directory:
            return
        # If the file has moved from normal to temp file ext, then see if it exists inside the timers and remove it from the timers and don't update the hash
        if self.is_transient_file(event.src_path):
            with self.lock:
                if event.src_path in self.timers:
                    self.timers[event.src_path].cancel()
                self.timers.pop(event.src_path, None)
                rel_path = str(Path(event.src_path).relative_to(self.folder_path)) #Relative to folder_path
                if rel_path in self.current_hashes:
                    self.current_hashes.pop(rel_path, None)

        src_is_temp = self.is_transient_file(event.src_path)
        dest_is_temp = self.is_transient_file(event.dest_path)
        if src_is_temp and not dest_is_temp:  # Temp -> Normal
            with self.lock:
                if event.src_path in self.timers: #Because my src path is temp, I need to remove its value
                    self.timers[event.src_path].cancel()
                self.timers.pop(event.src_path, None)
                rel_path = str(Path(event.src_path).relative_to(self.folder_path))
                if rel_path in self.current_hashes:
                    self.current_hashes.pop(rel_path, None)
            print(f"File modified: {event.dest_path}") #This was called by temp -> normal file, so different operators can produce different filesystem work
            self.debounce_file(event.dest_path) #Since the file gets to normal, debounce will be checked

        if src_is_temp and dest_is_temp: # Temp -> Temp
            with self.lock:
                if event.src_path in self.timers:
                    self.timers[event.src_path].cancel()
                if event.dest_path in self.timers:
                    self.timers[event.dest_path].cancel()
                self.timers.pop(event.src_path, None)
                self.timers.pop(event.dest_path, None)
                src_rel = str(Path(event.src_path).relative_to(self.folder_path))
                dest_rel = str(Path(event.dest_path).relative_to(self.folder_path))
                if src_rel in self.current_hashes:
                    self.current_hashes.pop(src_rel)
                if dest_rel in self.current_hashes:
                    self.current_hashes.pop(dest_rel)
        if not src_is_temp and not dest_is_temp:
            print(f"Old Path: {event.src_path}")
            print(f"New Path: {event.dest_path}")
            with self.lock:
                if event.src_path in self.timers:  # If the old timer exists in the dict, remove it's entry
                    self.timers[event.src_path].cancel()
                self.timers.pop(event.src_path, None)
                rel_path = str(Path(event.src_path).relative_to(self.folder_path))  # Convert old absolute path to relative path
                if rel_path in self.current_hashes:
                    self.current_hashes.pop(rel_path)
                if self.isExcluded(event.dest_path):
                    return
            self.debounce_file(event.dest_path)  # Send the new path destination to the debounce

    def debounce_file(self, path):
        with self.lock:  # Acquires the lock and releases without any error
            if path in self.timers:  # If the path is in the dictionary that means it has been modified so reset the counter
                self.timers[path].cancel()  # Cancelling the prev timer and creating a new countdown

            freshTimer = Timer(1.0,lambda: self.calculate_after_delay(path, freshTimer))  # Creating the count again from 0
            #Calling lambda without parentheses will not call it immediately, but doing so with parentheses will do so
            # () immediately calls the function
            # the comma after targeted_path. That's what makes it a single-element tuple.

            self.timers[path] = freshTimer  # Assigning the new timer to the value of the path

        # We releases the lock before starting the timer so it's callback can acquire same lock without unncessary waiting
        freshTimer.start()

    def calculate_after_delay(self, path, timer):
        with self.lock:
            if self.timers.get(path) is not timer:  # IF my current path timer and previous old timer doesn't match return it
                return
            self.timers.pop(path, None)  # Removes the entry which has been exceeded the 1.0 seconds
        try:
            folder_to_rel = Path(path).relative_to(self.folder_path)  # Converts the absolute file path relative to folder path
            # Converts the absolute path to the Path object
            calculated_hash = calculate_hash(path) # Calculates the hash value of the file path

            with self.lock:
                self.current_hashes[str(folder_to_rel)] = calculated_hash
            # We made sure that every relative file can be added to the dictionary and it's hash value with
            # relative file as a key.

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

def run_monitor(targeted_path):
    observer = Observer()  # Observer object which starts file observing
    # .update() updates the dictionary... syntax -> destination.update(start)
    handler = SentinelHandler(targeted_path=targeted_path)  # Handles the changes made on OS which was detected by observer

    # Initially called verifying the baseline which checks if any modification occurred in the baseline, if they don't exists It creates them and proceeds.
    # If the baseline was not found it scans the folder initially then again passes the baseline with new hashes generated
    verifying_baseline = handler.verify_the_baseline(monitorPath="monitor.json", baselinePath="baseline_auth.json",
                                                     tar_path=targeted_path, new_hash=None)
    if verifying_baseline is None:
        new_hashes, skipped_list, excluded_extension = folderScan(targeted_path)

        handler.current_hashes.update(new_hashes)  # This populates the initial empty current_hashes with the intial scan results
        try:
            first_time_initialization = handler.verify_the_baseline(monitorPath="monitor.json",baselinePath="baseline_auth.json", tar_path=targeted_path,new_hash=new_hashes) #passing the new hash to the init baseline, now it runs properly
        except KeyboardInterrupt:
            print("Baseline initialization was stopped by the user")

        handler.excluded_extension.extend(excluded_extension)  # Appends the excluded extensions to the class, but we used
        # extension instead of append so that we can add each of it's element of an existing list
        if first_time_initialization is not True:
            print("Initialization Failed")
            sys.exit()
        else:
            print("Initial baseline created")
            print("The changes will still be recorded, If you want, you can run the program again to see all the files on the path")
            pass

    # If the baseline returns True, scan the folder, populate the existing dict which is live calculating hashes,and updates it
    # load the previous baseline's hash and then pass them for comparison
    elif verifying_baseline is True:
        returned_dict = load_json(monitorPath="monitor.json")
        savedFolderPath = Path(returned_dict["folder_path"]).resolve()  # It was a str so we have to convert to Path object first
        if targeted_path != savedFolderPath: #Earlier didnt converted the targeted path to the same type as savedFolderPath
            print("Baseline exists, but belongs to different folder")
            sys.exit()

        new_hashes, skipped_list, excluded_extension = folderScan(targeted_path)
        handler.current_hashes.update(new_hashes)
        handler.excluded_extension.extend(excluded_extension)
        extracted_key = returned_dict["files"]
        comparison(new_hashes, skipped_list, extracted_key)

    # If the returned values is False, i.e the File was changed and should be immediately prevent further scanning
    elif verifying_baseline is False:
        print("ALERT: Authentication Failed")
        sys.exit()
    observer.schedule(handler, path=targeted_path,recursive=True)  # Schedule the handling on the path with recursive file monitoring
    observer.start()  # Starts the observing in the background but returns immediately
    try:
        while True:  # used to prevent immediate return condition and keep the thread alive without hitting 100% CPU
            time.sleep(1)


    except KeyboardInterrupt:
        observer.stop()  # Stops the background process once we do CTRL+C

    observer.join()  # Waits for background process to stop then cleanly exists the thread

def validation_of_path(targeted_path):
    is_validate = True
    if not targeted_path.exists():
        print("ERROR! Invalid file path")
        is_validate = False
    elif not targeted_path.is_dir():
        print(f"'{targeted_path}' is a file not a directory")
        is_validate = False
    else:
        pass
    return is_validate

if __name__ == '__main__':
    try:
        target_path = input("Enter the path: ").strip()  # Takes the user input
        targeted_path = Path(target_path).resolve()
        if validation_of_path(targeted_path) is False:
            sys.exit()
        run_monitor(targeted_path=targeted_path)
    except KeyboardInterrupt:
        print("\nERROR : User stopped the program")
