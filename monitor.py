import hashlib
from pathlib import Path
import json
import os
import sys

# import time

countModifiedFiles = 0
countUnchangedFiles = 0
countNewFilesDetected = 0
countDeletedFiles = 0
skipped_list_count = 0
monitorPath = "monitor.json"


def load_json(monitorPath=None):  # load the existing dictionaries from the monitor json file
    if monitorPath is None:
        monitorPath = "monitor.json"
    with open(monitorPath, "r") as file:
        loadedJson = json.load(file)
        return loadedJson


# saves the returned dictionary value into new_hashes

def update_json(new_hashes, folder_path, monitorPath=None):  # dump the value into the monitor.json file
    if monitorPath is None:
        monitorPath = "monitor.json"
    baseline = {
        "folder_path": str(folder_path),
        "files": new_hashes
    }
    with open(monitorPath, "w") as file: #Updating the path from file_path to monitorPath
        #If the baseline is created, it should be inside the monitorPath not the filePath.
        json.dump(baseline, file, indent=4)


def printSummary():
    print("======================")
    print(f"Modified files: {countModifiedFiles}")
    print(f"Unchanged files: {countUnchangedFiles}")
    print(f"New files: {countNewFilesDetected}")
    print(f"Deleted files: {countDeletedFiles}")
    print(f"Skipped files: {skipped_list_count}")
    print("======================")


def calculate_hash(file_path):
    with open(file_path, "rb") as file:
        digest = hashlib.file_digest(file, "sha256")
        finalHash = digest.hexdigest()
    return finalHash


# def test_calculate_hash(tmp_path):

def folderScan(userEnterFolderPath):
    new_hashes = {}
    skipped_list = []
    excluded_extension = []
    validExtensions = (
        ".jpg", ".jpeg", ".pdf", ".png", ".mkv", ".mov", ".mp4",
        ".wav", ".avi", ".mp3", ".gif", ".svg", ".webp", ".doc",
        ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods",
        ".rtf", ".txt", ".csv", ".zip", ".rar", ".7z", ".tar",
        ".gz", ".tar.gz", ".tgz"
    )
    contentsOfFolder = Path(userEnterFolderPath)
    validateTheInput = ""
    validateDoubleInput = ""
    if not contentsOfFolder.exists():  # Checks for the path user enters and checks it if it exists or not
        return None

    if contentsOfFolder.is_file():  # Checks if the path entered is a file
        print(f"'{userEnterFolderPath}' is not a file")
        sys.exit()  # to avoid any program to move further,as it will cause unpacking error
    print("=======================================================")
    userChooseSkipExt = input("Do you wish to exclude any file from scanning?(Y/N): ").lower().strip()
    print("=======================================================")
    if userChooseSkipExt == 'n':
        print(
            "NOTE: SCANNING ENTIRELY WILL TAKE SOME TIME AS IT WILL SCAN THROUGH THE ENTIRE HUGE FILES TOO IN A FOLDER")
        pass
    elif userChooseSkipExt == 'y':
        print("")
        print("******************************************************************************************************")
        print("Tip: Skipping the large files like movies or large documents could explicitly reduce the scanning time")
        print("******************************************************************************************************")
        print("")
        print("==============================================================")
        validateTheInput = input("Enter the extension you want to exclude:(ex: .pdf, .mkv): ").lower().strip()
        print("=============================================================")
        # Check if the entered extension is correct and if it doesnt exists in the entered path
        while not validateTheInput.endswith(validExtensions):
            print("ERROR! Not a valid file extension")
            print("==============================================================================")
            validateTheInput = input("Enter the extension you want to exclude:(ex: .pdf, .mkv): ").lower().strip()
            print("==============================================================================")
        excluded_extension.append(validateTheInput)
        print("==============================================================")
        doubleInput = input("Do you want to skip more files?:(Y/N): ").lower().strip()
        print("==============================================================")
        if doubleInput == 'y':
            print("==============================================================================")
            validateDoubleInput = input("Enter the extension you want to exclude:(ex: .pdf, .mkv): ").lower().strip()
            print("==============================================================================")
            while not validateDoubleInput.endswith(validExtensions):
                print("ERROR! Not a valid file extension")
                print("==============================================================================")
                validateDoubleInput = input("Enter the extension you want to exclude:(ex: .pdf, .mkv): ").lower().strip()
                print("==============================================================================")
            excluded_extension.append(validateDoubleInput)
        elif doubleInput == 'n':
            pass
        else:
            print("Not a valid input\nTry again!")
            sys.exit()
    else:
        print("Not a valid input\nTry again!")
        sys.exit()

    for item in contentsOfFolder.rglob("*"):  # This .rglob("*") -> will search for the files and folders in the directories and sub-dir recusively in the given path object
        relative_path = item.relative_to(contentsOfFolder)  # give me the relative path of the ITEMS which are starting from the monitored root (contentsOfFolder)
        relativePathStr = str(relative_path)

        if item.is_file() and (item.suffix.lower() == validateTheInput or item.suffix.lower() == validateDoubleInput):
            skipped_list.append(relativePathStr)
            global skipped_list_count
            skipped_list_count += 1
        if item.is_file() and (item.suffix.lower() != validateTheInput and item.suffix.lower() != validateDoubleInput):
            # start = time.time() #To check how much time does a file takes to scanned
            finalHashValue = calculate_hash(item)
            new_hashes[relativePathStr] = finalHashValue
            # end = time.time()
            # print(f"{relativePathStr} took: {end - start:.2f} Seconds")
    if len(new_hashes) == 0 and len(skipped_list) == 0:  # Checks if the folder exists but it has no files
        print(f"'{userEnterFolderPath}' contains no Files")
        sys.exit()
    if len(new_hashes) == 0 and len(skipped_list) != 0:
        for file in skipped_list:
            print(f"'{file}'")
        print(f"Your '{userEnterFolderPath}' contains only excluded file(s)")
        sys.exit()
    return new_hashes, skipped_list, excluded_extension  # Always save the return value in the variable. One line can return mulitple return variables


def validDateFolder(file_path):
    isFound = True
    if not file_path.exists():
        print("ERROR! Path not found")
        isFound = False
    elif not file_path.is_dir():
        print(f"'{file_path}' is a file not directory")
        isFound = False
    else:
        pass
    return isFound


def userAccessSkippedFiles(skipped_list):
    isFileSkipped = True

    while isFileSkipped:
        if not skipped_list:
            print("No files were skipped")
            return False
        else:
            userChoice = input("Do you wish to see the skipped files? (Y/N): ").lower().strip()
            if userChoice == "y":
                for files in skipped_list:
                    print(f"{files}")
                isFileSkipped = False
            elif userChoice == "n":
                print("Thankyou")
                isFileSkipped = False
            else:
                print("Invalid Input")

    return None


def comparison(current_scan, skipped_scan, previous_scan):  # requires parameters because the func doesn't know what we are iterating over
    for key in current_scan:
        if key in previous_scan:
            if current_scan[key] != previous_scan[key]:
                print(f"'{key}' <--- WAS MODIFIED")
                global countModifiedFiles  # to modify the variable inside the function, python will not think it as a new variable
                countModifiedFiles += 1
            else:
                global countUnchangedFiles
                countUnchangedFiles += 1
            print(key)
        if key not in previous_scan:
            print(f"NEW FILE DETECTED ----> : '{key}'")
            global countNewFilesDetected
            countNewFilesDetected += 1

    # Checking if the file is not in the new scanned result, if not then printing it's name
    for key in previous_scan:
        if key not in current_scan and key in skipped_scan:
            pass

        if key not in current_scan and key not in skipped_scan:
            missingFile = key
            print(f"File deleted: {missingFile}")
            global countDeletedFiles
            countDeletedFiles += 1

try:
    if __name__ == '__main__':
        print("================================================")
        userInput = input("Enter the folder path: ").strip()
        while not userInput:
            print("Path cannot be empty")
            userInput = input("Enter the folder path: ").strip()

        userEnterFolderPath = Path(userInput).resolve()
        print("================================================")

        new_hashes = {}
        folderPath = {}
        skipped_list = []
        file_path = userEnterFolderPath
        if os.path.exists(monitorPath):
            returnedDic = load_json()

            savedFolderPath = Path(returnedDic["folder_path"]).resolve()
            savedFilesWithHash = returnedDic["files"]

            # Stop the right before comparison and prints the error.
            if not validDateFolder(file_path):
                sys.exit()
            if savedFolderPath != userEnterFolderPath:
                print("Baseline exists, belongs to different folder")
                sys.exit()

            print("Path verified")
            result = folderScan(userEnterFolderPath)
            if result is None:
                print("ERROR! Path not found")
                sys.exit()
            new_hashes, skipped_list, excluded_extension = result

            comparison(new_hashes, skipped_list, savedFilesWithHash)

            printSummary()

            update_json(new_hashes, userEnterFolderPath)

            userAccessSkippedFiles(skipped_list)

        else:
            result = folderScan(userEnterFolderPath)

            if result is None:
                print("ERROR! Path not found")
                sys.exit()

            new_hashes, skipped_list, excluded_extension = result

            update_json(new_hashes, userEnterFolderPath)

            print("No baseline found")
            print("Initial baseline created successfully")
            print("Run the program again to detect the changes")


except json.JSONDecodeError:
    print("Error: monitor.json contains invalid JSON")
except KeyError:
    print("Warning: either folder_path or files are missing from JSON data.")
except FileNotFoundError:
    print("Folder not found")
except NotADirectoryError:
    print("Not a folder")
except Exception as e:
    print(f"An error occurred: {e}")
except KeyboardInterrupt:
    print("\nERROR : User stopped the program")
# Note: Video files such as .mpv, .mp4 and .avi etc are currently excluded to reduce the scanning time.
# They are intentionally skipped, not treated as deleted.
# A future version may allow users to configure which file types are monitored or view skipped files individually.
