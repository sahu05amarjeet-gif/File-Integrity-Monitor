import hashlib
import os
from json import JSONDecodeError

import pytest

import monitor
# from unittest import result
import json
from monitor import calculate_hash, validDateFolder, comparison, countUnchangedFiles, folderScan, update_json, load_json
from watcher import SentinelHandler

def test_calculate_hash(tmp_path):
    file_path = tmp_path / "test.txt"
    file_path.write_text("Hello world")
    byted = file_path.read_bytes()
    expectedShaValue = hashlib.sha256(byted)
    expectedHash = expectedShaValue.hexdigest()
    actualHash = calculate_hash(file_path)
    assert expectedHash == actualHash


def test_validate_folder(tmp_path):
    file_path = tmp_path / "testValidateFolder.txt"
    folder = tmp_path / "my_test_folder"
    non_existing_file = tmp_path / "non_exisiting_file.txt"
    folder.mkdir()
    result1 = validDateFolder(folder)

    file_path.write_text("Hello world")
    result2 = validDateFolder(file_path)

    result3 = validDateFolder(non_existing_file)
    assert result1 == True
    assert result2 == False
    assert result3 == False


def test_comparison_unchanged(tmp_path, monkeypatch):
    file_path = tmp_path / "test_comparison.txt"
    current_scan = {file_path: "abcdef1234"}
    previous_scan = {file_path: "abcdef1234"}
    skipped_scan = []
    monkeypatch.setattr(monitor, "countUnchangedFiles", 0)
    comparison(current_scan, skipped_scan, previous_scan)
    assert monitor.countUnchangedFiles == 1


def test_comparison_modified(tmp_path, monkeypatch):
    file_path = tmp_path / "test_modified_comparison.txt"
    # Modified files
    currentScan = {file_path: "abcccdd3344"}
    previousScan = {file_path: "abbccdde3345"}
    skippedScan = []
    monkeypatch.setattr(monitor, "countModifiedFiles", 0)
    comparison(currentScan, skippedScan, previousScan)
    assert monitor.countModifiedFiles == 1


def test_comparison_new_file_detected(tmp_path, monkeypatch):
    old_file = tmp_path / "old_file.txt"
    new_file = tmp_path / "new_file.txt"
    currentScan = {new_file: "abc345"}
    previousScan = {old_file: "abc345"}
    skippedScan = []
    monkeypatch.setattr(monitor, "countNewFilesDetected", 0)
    comparison(currentScan, skippedScan, previousScan)
    assert monitor.countNewFilesDetected == 1


def test_comparison_deleted_files(tmp_path, monkeypatch):
    old_file = tmp_path / "old_file.txt"
    new_file = tmp_path / "new_file.txt"
    currentScan = {new_file: "abc345"}
    previousScan = {old_file: "abc345"}
    skippedScan = []
    monkeypatch.setattr(monitor, "countDeletedFiles", 0)
    comparison(currentScan, skippedScan, previousScan)
    assert monitor.countDeletedFiles == 1


def test_folder_scan_new_hashes(tmp_path, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "n")
    first_folder = tmp_path / "first_folder"
    first_folder.mkdir()
    first_file = first_folder / "first_text.txt"
    second_file = first_folder / "second_text.txt"
    first_file.write_text("Hello World!")
    second_file.write_text("Hello")
    folder_scan = folderScan(first_folder)
    hashes, skipped, excluded_extension = folderScan(first_folder)
    first_file_hash = calculate_hash(first_file)
    second_file_hash = calculate_hash(second_file)
    total = {"first_text.txt": first_file_hash,  # Relative file path name
             "second_text.txt": second_file_hash}
    assert hashes == total


def test_folder_exclusion(tmp_path, monkeypatch):
    inputs = ["y", ".jpg", "n"]
    input_iterator = iter(inputs)
    monkeypatch.setattr("builtins.input", lambda _: next(input_iterator))
    folder = tmp_path / "check_exclusion"
    folder.mkdir()
    notes = folder / "notes.txt"
    notes.write_text("This is our notes of Java Programming")
    photos = folder / "photo.jpg"
    photos.write_text("doraemon-and-nobita")
    pdfs = folder / "document.pdf"
    pdfs.write_text("school_docs")
    hashes, skipped_list, excluded_extension = folderScan(folder)
    assert "photo.jpg" in skipped_list
    assert "notes.txt" in hashes
    assert "document.pdf" in hashes
    assert "photo.jpg" not in hashes
    assert excluded_extension == [".jpg"]


def test_folder_multiple_exclusion(tmp_path, monkeypatch):
    inputs = ["y", ".mkv", "y", ".pdf"]
    inputs_iter = iter(inputs)
    monkeypatch.setattr("builtins.input", lambda _: next(inputs_iter))
    folder = tmp_path / "test_multiple_exclusion"
    folder.mkdir()

    document = folder / "document.pdf"
    document.write_text("OOPs in java vs Python")
    photo = folder / "photo.jpg"
    photo.write_text("happy_pics")
    text = folder / "text.txt"
    text.write_text("encryption")
    movie = folder / "movie.mkv"
    movie.write_text("lost-1080p-fhd")
    hashes, skipped_file, excluded_extension = folderScan(folder)

    assert "movie.mkv" in skipped_file
    assert "document.pdf" in skipped_file
    assert "photo.jpg" in hashes
    assert "text.txt" in hashes
    assert "movie.mkv" not in hashes
    assert "document.pdf" not in hashes
    assert excluded_extension == [".mkv", ".pdf"]


def test_updated_json(tmp_path, monkeypatch):
    folder = tmp_path / "userEnterFolder"
    folder.mkdir()
    monitorPath = tmp_path / "monitor.json"
    sample = {"test.txt": "assd223",
              "test2.jpg": "d13213s"}
    update_json(sample, folder, monitorPath)
    jsonFile = load_json(monitorPath)

    expected = {
        "folder_path": str(folder),
        "files": sample
    }
    # Check edge cases
    assert monitorPath.exists()
    assert expected == jsonFile


def test_load_json_empty_file(tmp_path, monkeypatch):
    monitorPath = tmp_path / "monitor.json"
    monitorPath.touch()
    with pytest.raises(json.JSONDecodeError):
        load_json(monitorPath)

def test_missing_file(tmp_path, monkeypatch):
    monitorPath = tmp_path / "monitor.json"
    with pytest.raises(FileNotFoundError):
        load_json(monitorPath)


def test_json_valid_file(tmp_path, monkeypatch):
    monitorPath = tmp_path / "monitor.json"
    sample = {
        "testing.txt": "abc1234",
        "nature.jpg": "6tr23"
    }
    with open(monitorPath, "w") as file:
        sampled = json.dump(sample, file)

    loaded_json = load_json(monitorPath)
    assert loaded_json == sample


def test_nested_structure(tmp_path, monkeypatch):
    firstFolder = tmp_path / "first"
    secondFolder = firstFolder / "second"  # Created a nested folder aka subdirectory
    firstFolder.mkdir()
    secondFolder.mkdir()
    firstFile = firstFolder / "file.txt"  # Created each file in each folder
    firstFile.write_text("Hello")  # Write a value in it
    secondFile = secondFolder / "image.jpg"
    secondFile.write_text("Hello World")
    monkeypatch.setattr("builtins.input",
                        lambda _="": "n")  # Mock the inputs, default is n if 1 parameter is given, else 0
    new_hashes, skipped_list, excluded_extension = folderScan(firstFolder)
    firstFileHashValue = calculate_hash(firstFile)  # Indivisually calculated the hash values
    secondFileHashValue = calculate_hash(secondFile)
    expectedHash = {  # Make sure that we use the relative path i.e file.txt
        "file.txt": firstFileHashValue,
        "second/image.jpg": secondFileHashValue
    }
    assert expectedHash == new_hashes
    assert len(skipped_list) == 0


def test_folder_with_no_files(tmp_path, monkeypatch):
    folder = tmp_path / "tempFolder"  # Created a temp folder
    folder.mkdir()
    monkeypatch.setattr("builtins.input", lambda _="": "n")  # Input values by default n
    with pytest.raises(SystemExit):  # Checks if it creates a sys.exit() then call the folderScan(folder) inside it
        folderScan(folder)


def test_skipped_files_and_deletion_detection(tmp_path, monkeypatch):
    prevBaseline = {  # Creating a baseline containing two files
        "first.txt": "aba33",
        "second.txt": "cbd334"
    }
    currentBaseline = {  # Current scan with only one file from the previous Scan
        "first.txt": "aba33"
    }

    skippedScan = ["second.txt"]  # Checking the file isnt deleted it was moved to skipped list
    monkeypatch.setattr(monitor, "countDeletedFiles", 0)  # Resetting the counter to 0 for each assertion
    comparison(currentBaseline, skippedScan, prevBaseline)  # passing the values
    assert countUnchangedFiles == 0


def test_empty_dictionary_comparison(tmp_path, monkeypatch):
    currentBaseline = {}
    previousBaseline = {}
    skipped_list = []
    # Checking if the global counters doesn't change after each iteration as all the dict are empty
    monkeypatch.setattr(monitor, "countDeletedFiles", 0)
    monkeypatch.setattr(monitor, "countUnchangedFiles", 0)
    monkeypatch.setattr(monitor, "countModifiedFiles", 0)
    monkeypatch.setattr(monitor, "countNewFilesDetected", 0)
    comparison(currentBaseline, skipped_list, previousBaseline)
    assert monitor.countUnchangedFiles == 0
    assert monitor.countNewFilesDetected == 0
    assert monitor.countDeletedFiles == 0
    assert monitor.countModifiedFiles == 0


def test_empty_current_with_previous_contains(tmp_path, monkeypatch):
    currentBaseline = {}  # Empty dictionary
    previousBaseline = {
        # Previous dictionary with values, this helps in understanding if the file was skipped or deleted
        "name.txt": "332abc"
    }
    skipped_list = []  # File was not skipped confirmed
    monkeypatch.setattr(monitor, "countDeletedFiles", 0)  # Resetting the counter to 0
    comparison(currentBaseline, skipped_list, previousBaseline)
    assert monitor.countDeletedFiles == 1  # Checking if the file is deleted the counter should move to 1


def test_check_invalid_extension_by_user(tmp_path, monkeypatch):
    folder = tmp_path / "first"
    folder.mkdir()
    file2 = folder / "first.txt"
    file = folder / "movie.mkv"
    file.write_text("Hello World")
    file2.write_text("Hello")
    inputs = ["y", ".zzz", ".mkv", "n"]
    iterate_choices = iter(inputs)
    monkeypatch.setattr("builtins.input", lambda _: next(iterate_choices))
    new_hash, skipped_list, excluded_extension = folderScan(folder)
    assert "first.txt" in new_hash
    assert "first.txt" not in skipped_list
    assert "movie.mkv" in skipped_list
    assert "movie.mkv" not in new_hash

def test_existing_baseline_overwrite(tmp_path):
    folder = tmp_path / "first"
    folder.mkdir()
    files = folder / "monitor.json"
    sample = {
        "test.txt" : "abc123",
        "movie.mkv" : "rr3sc"
    }
    with open(files, "w") as file:
        json.dump(sample, file)
    newSample = {
        "series.mp4" : "zzbcre3",
        "jump.jpg" : "tbe34"
    }
    update_json(newSample, folder, files) #Should have been files not file, that will cause TextIOWrapper
    loadedJson = load_json(files)
    expectedHash = {
        "folder_path" : str(folder),
        "files" : newSample
    }
    assert loadedJson == expectedHash

def test_folder_containing_excluded_files(tmp_path, monkeypatch):
    folder = tmp_path / "first"
    folder.mkdir()
    firstFile = folder / "test.txt"
    secondFile = folder / "movie.mp4"
    firstFile.write_text("Hello im going out")
    secondFile.write_text("good night")
    inputs = ["y", ".txt", "y", ".mp4"]
    input_iterator = iter(inputs)
    monkeypatch.setattr("builtins.input", lambda _: next(input_iterator))
    with pytest.raises(SystemExit):
        folderScan(folder)
def test_integeration(tmp_path, monkeypatch):
    folder = tmp_path / "first"
    folder.mkdir()
    file = tmp_path / "monitor.json"
    file2 = folder / "test.txt"
    file3 = folder / "image.jpg"
    file2.write_text("This is a testing file")
    file3.write_text("Nature Image")
    monkeypatch.setattr("builtins.input", lambda _="": "n")
    assert not file.exists()
    new_hashes, skipped_list, excluded_extension = folderScan(folder)
    update_json(new_hashes, folder, file)
    expected = {
        "folder_path" : str(folder),
        "files" : new_hashes
    }
    assert expected == load_json(file) #load_json() reads the updated dictionary

def test_existing_baseline_workflow(tmp_path, monkeypatch):
    folder = tmp_path / "first"
    folder.mkdir()
    file = folder / "test.txt"
    file.write_text("Hello World") #Created a new file with some text in it
    monkeypatch.setattr(monitor, "countModifiedFiles", 0) #Reset the counter to 0
    monkeypatch.setattr("builtins.input", lambda _="": "n") #Input = "n"
    new_hashes, skipped_list, excluded_extension = folderScan(folder) #Calculate the hash of the folder
    update_json(new_hashes, folder) #Update the folder in the main json file like the structure {folder_path : ... //next line// files : OLD HASH}
    file.write_text("Hello") #Updates the text
    new_hash, skipList, excluded_extension = folderScan(folder) #If the text was updated then so the hash value will be
    previousBaseline = load_json() #Load the previous json.. why? to get the previous hash for comparison if the value has been changed
    comparison(new_hash, skipList, previousBaseline["files"]) #We don't want entire dictionary of the old hash just the files which store the hash value
    update_json(new_hash, folder) #Update it so the new hash will be saved into the json like {folder_path : ... //next line// files : NEW HASH}
    currentBaseline = load_json() #Loads the new hash
    assert monitor.countModifiedFiles == 1 #If counter updates that means the file has been modified
    assert previousBaseline["files"] != currentBaseline["files"]  #the hash of both the baselines shouldn't match
    assert currentBaseline["files"] == new_hash #currentBaseline's hash should match new hash

def test_first_time_key_generation(tmp_path):
    handler = SentinelHandler(tmp_path) #instantiate the object of the class
    returned_key = handler.generate_secret_keys(tmp_path) #Calls the method passing a tmp path
    assert len(returned_key) == 32 #Checking the length of the returned key
    assert (tmp_path / "secret.key").exists() #Checking if the path has a secret.key inside the needed folder
    readFile = (tmp_path / "secret.key").read_bytes() #Read the secret.key if exists in bytes
    assert readFile == returned_key #compare the bytes of both the files

def test_existing_key(tmp_path):
    handler = SentinelHandler(tmp_path)
    temp_dir = tmp_path / "temp"
    first_secret_keys = handler.generate_secret_keys(tmp_path)
    sec_secret_keys = handler.generate_secret_keys(tmp_path)
    assert first_secret_keys == sec_secret_keys
    assert (tmp_path / "secret.key").read_bytes() == first_secret_keys

def test_invalid_key(tmp_path):
    handler = SentinelHandler(tmp_path)
    temp_dir = tmp_path / "first"
    temp_dir.mkdir(exist_ok=True) #Idempotent python creates if the file doesnt exists if already exists then doesnt return the Error
    invalid_secret_file = temp_dir / "secret.key"
    invalid_key = invalid_secret_file.write_bytes(os.urandom(16)) #Trying smaller value which makes it invalid
    with pytest.raises(SystemExit):
        valid_key = handler.generate_secret_keys(temp_dir)

def test_consistency(tmp_path):
    handler = SentinelHandler(tmp_path)
    folderPath = tmp_path / "tempBaseline"
    folderPath.mkdir()
    loadedKey = handler.generate_secret_keys(tmp_path)
    sampleBaseline = {
        "folder_path": str(folderPath),
        "files" : {
            "first.txt" : "abc1234",
            "second.txt" : "xyz443"
        }
    }
    first_baseline_key_check = handler.generate_hmac(sampleBaseline, loadedKey) #Calling same function twice doesnt changes the hash
    second_baseline_key_check = handler.generate_hmac(sampleBaseline, loadedKey)

    assert first_baseline_key_check == second_baseline_key_check

def test_tamper_detection(tmp_path):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    loadedKey = handler.generate_secret_keys(tmp_path)
    sampleBaseline = {
        "folder_path" : str(folder),
        "files" : {
            "first.txt" : "abz992",
            "third.txt" : "abc123"
        }
    }

    sampleBaseline2 = {
        "folder_path": str(folder),
        "files": {
            "first.exe": "abz966",
            "third.txt": "abc123"
        }
    }
    first_check = handler.generate_hmac(sampleBaseline, loadedKey)
    second_check = handler.generate_hmac(sampleBaseline2, loadedKey)

    assert first_check != second_check

def test_hmac_verification_on_start(tmp_path):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    loadedKey = handler.generate_secret_keys(tmp_path)
    sampleBaseline = {
        "folder_path" : str(folder),
        "files" : {
            "first.txt" : "abz992",
            "third.txt" : "abc123"
        }
    }
def test_first_time_initialization(tmp_path): #Both json doesn't exists
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    newHashes = { #Update json already updates the hashes no need to create one or it will be a nested structure
        "test.txt": "abc342",
        "video.mp4": "vbe332"
    }
    temp_file = tmp_path / "keys"
    temp_file.mkdir()
    testingFunction = handler.verify_the_baseline(monitorPath=tmp_path/"monitor.json", baselinePath=tmp_path / "baseline_auth.json", new_hash=newHashes, tar_path=folder, key_dir=temp_file)
    #We never use the original files and keys that;s why i created temp path for json and fake key for key files
    assert testingFunction == True
    assert (tmp_path / "monitor.json").exists()
    assert (tmp_path / "baseline_auth.json").exists()
    assert (temp_file / "secret.key").exists()





