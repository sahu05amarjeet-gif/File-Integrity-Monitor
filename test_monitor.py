import hashlib
import hmac
import os
import time
from pathlib import Path

import pytest

import monitor
# from unittest import result
import json
from monitor import calculate_hash, validDateFolder, comparison, countUnchangedFiles, folderScan, update_json, load_json, userAccessSkippedFiles
from watcher import SentinelHandler, run_monitor
import watcher
from watchdog.events import FileCreatedEvent, FileModifiedEvent, FileMovedEvent, DirModifiedEvent, DirCreatedEvent, \
    DirMovedEvent, FileDeletedEvent
from unittest.mock import MagicMock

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

def test_user_access_skipped_file(capsys):
    #No files were skipped
    skipped_list = []
    result = monitor.userAccessSkippedFiles(skipped_list) #Call the function
    captured = capsys.readouterr()
    assert result is False
    assert "No files were skipped" in captured.out

def test_user_access_skipped_file_contains_file(capsys, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _="" : 'Y')
    skipped_list = ["file1.txt", "file2.txt"]
    result = monitor.userAccessSkippedFiles(skipped_list=skipped_list)
    captured = capsys.readouterr()
    assert result is None
    assert "file1.txt" in captured.out #For loop prints the file, that's why we used capsys
    assert "file2.txt" in captured.out

def test_user_skipped_list_choice_is_no(capsys, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _="" : "N")
    skipped_list = ["file1.txt", "file2.txt"]
    result = monitor.userAccessSkippedFiles(skipped_list=skipped_list)
    captured_text = capsys.readouterr()

    assert "Thankyou" in captured_text.out
    assert result is None

def test_user_skipped_list_choice_is_invalid(capsys, monkeypatch):
    mock_input = MagicMock(side_effect=['z', 'n']) #Successive calls on each step, first z followed by n
    monkeypatch.setattr("builtins.input", mock_input)
    skipped_list = ["test1.txt", "test2.txt"]
    result = monitor.userAccessSkippedFiles(skipped_list=skipped_list)
    captured_text = capsys.readouterr()

    assert result is None
    assert "Invalid Input" in captured_text.out
    assert "Thankyou" in captured_text.out
    assert mock_input.call_count == 2

def test_check_extension_exclusion(tmp_path):
    handler = SentinelHandler(tmp_path)
    temp_path = tmp_path / "first.TXT"
    temp_path.write_text("Hello")
    handler.excluded_extension = [".txt"] #here handler = self, so we need to inspect if our extension is in the excluded_ext
    return_value = handler.isExcluded(temp_path)
    assert return_value is True

def test_check_no_extension_exclusion(tmp_path):
    handler = SentinelHandler(tmp_path)
    temp_path = tmp_path / "first.TXT"
    temp_path.write_text("Hello")
    handler.excluded_extension = [] #No extension, so returning false
    return_value = handler.isExcluded(temp_path)
    assert return_value is False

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
    #We never use the original files and keys that's why i created temp path for json and fake key for key files

    #If some one modifies the "monitor.json" we should compare it
    saved_secret_key = (temp_file / "secret.key").read_bytes() #secret.key where we saved it just read it
    generated_hmac = handler.load_hmac(baselinePath=tmp_path / "baseline_auth.json") #load the prev generated hmac
    saved_baseline = load_json(monitorPath=tmp_path/"monitor.json") #call the saved baseline of dict
    generate_frsh_baseline = handler.generate_hmac(baseline=saved_baseline, secret_key=saved_secret_key) #generate the fresh baseline

    assert testingFunction == True
    assert (tmp_path / "monitor.json").exists()
    assert (tmp_path / "baseline_auth.json").exists()
    assert (temp_file / "secret.key").exists()
    assert len(saved_secret_key) == 32
    assert generate_frsh_baseline
    assert not (tmp_path / "monitor.json.tmp").exists() #Verifies both the temp files created by function is removed
    assert not (tmp_path / "baseline_auth.json.tmp").exists()
    assert newHashes == saved_baseline["files"] #Verifies the new hashes matches the loaded hash from the baseline
    assert saved_baseline["folder_path"] == str(folder) #Checks if my saved_baseline's folder path matches the folder path as a string
    assert hmac.compare_digest(generated_hmac, generate_frsh_baseline)

def test_interruption_during_initialization(tmp_path, monkeypatch):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    newHash = {
        "test.txt" : "abc1234",
        "video.mp4" : "abcd1234"
    }
    temp_file = tmp_path / "keys"
    temp_file.mkdir()
    mock_replace = MagicMock(side_effect=KeyboardInterrupt)
    monkeypatch.setattr(os, "replace", mock_replace)
    with pytest.raises(SystemExit): #It might raise an error
        handler.verify_the_baseline(monitorPath=tmp_path/"monitor.json", baselinePath=tmp_path/"baseline_auth.json", new_hash=newHash, tar_path=folder, key_dir=temp_file)

    assert not (tmp_path / "monitor.json.tmp").exists()
    assert not (tmp_path / "baseline_auth.json.tmp").exists()
    mock_replace.assert_called_once()

def test_interruption_during_second_replacement(tmp_path, monkeypatch):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    newHash = {
        "test.txt": "abc1234",
        "video.mp4": "abcd1234"
    }
    temp_file = tmp_path / "keys"
    temp_file.mkdir()
    original_ans = os.replace #Saves a backup reference to python's real os.replace function before monkeypatch overwrites os.replace
    #If called inside a function, then it will be infinite loop.
    calls = 0 #Acts as a counter to which call is currently running
    def fake_replace(src, dst, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1: #If call is 1, return the original_ans
            return original_ans(src, dst, **kwargs)
        raise OSError #If not then raise the error
    mock = MagicMock(side_effect=fake_replace)
    monkeypatch.setattr(os, "replace", mock)
    with pytest.raises(SystemExit): #Raised a system exit
        handler.verify_the_baseline(monitorPath=tmp_path/"monitor.json", baselinePath=tmp_path/"baseline_auth.json", tar_path=folder, new_hash=newHash, key_dir=temp_file)
    assert not (tmp_path / "monitor.json.tmp").exists()
    assert not (tmp_path / "baseline_auth.json.tmp").exists()
    assert not (tmp_path / "monitor.json").exists()
    assert not (tmp_path / "baseline_auth.json").exists()
    assert mock.call_count == 2 #Why twice? 1st time was successful, second time the error occurred

def test_interruption_before_first_replacement(tmp_path, monkeypatch): #OSError before the first replacement succeeds
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    newHashes = {
        "test.txt" : "abcd1234",
        "video.mp4" : "abc321"
    }
    temp_file = tmp_path / "keys"
    temp_file.mkdir()
    mock_result = MagicMock(side_effect=OSError)
    monkeypatch.setattr(os, "replace", mock_result)
    with pytest.raises(SystemExit):
        handler.verify_the_baseline(monitorPath=tmp_path/"monitor.json",baselinePath=tmp_path/"baseline_auth.json", new_hash=newHashes, tar_path=folder, key_dir=temp_file)
    mock_result.assert_called_once()
    assert not (tmp_path / "monitor.json.tmp").exists()
    assert not (tmp_path / "baseline_auth.json.tmp").exists()
    assert not (tmp_path / "monitor.json").exists()
    assert not (tmp_path / "baseline_auth.json").exists()

def test_rollback_failure(tmp_path, monkeypatch, caplog):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    temp_file = tmp_path / "keys"
    temp_file.mkdir()
    newHashes = {
        "test.txt": "abcd1234",
        "video.mp4": "abc321"
    }
    original_os = os.replace
    calls = 0
    def fake_result(src, dst, *args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return original_os(src, dst, *args, **kwargs)
        raise OSError

    original_remove = os.remove
    target_path = tmp_path / "monitor.json"
    def fake_remove(path, *args, **kwargs):#here we needed a specific condition to prevent it from proceeding, that's why we used a separate test function to to make that happen. Or else everything would have stopped if i passed the one liner
        if Path(path) == target_path: #Checks if the path we got is same as the target path, if yes then throw error rest all cleanup is successful
            raise OSError("Rollback failed")
        return original_remove(path, *args, **kwargs)
    mock_result = MagicMock(side_effect=fake_result)
    mock_remove_value = MagicMock(side_effect=fake_remove)
    monkeypatch.setattr(os, "replace", mock_result)
    monkeypatch.setattr(os, "remove", mock_remove_value)

    with pytest.raises(SystemExit):
        handler.verify_the_baseline(monitorPath=tmp_path/"monitor.json", baselinePath=tmp_path/"baseline_auth.json", tar_path=folder, new_hash=newHashes, key_dir=temp_file)
    assert not (tmp_path / "monitor.json.tmp").exists()
    assert (tmp_path / "monitor.json").exists()
    assert not (tmp_path / "baseline_auth.json.tmp").exists()
    assert not (tmp_path / "baseline_auth.json").exists()
    mock_remove_value.assert_any_call(tmp_path / "monitor.json") #Rollback should be done only for monitor.json
    #called_once_ was the cause because the remove was called 3 times it should be checked for 3 times called rather than once
    assert mock_remove_value.call_count == 3
    assert "Rollback failed" in caplog.text


def test_cleanup_error_succeed(tmp_path, monkeypatch, caplog):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    newHashes = {
        "test.txt": "abcd1234",
        "video.mp4": "abc321"
    }
    temp_file = tmp_path / "keys"
    temp_file.mkdir()

    original_remove = os.remove
    target_path = tmp_path / "monitor.json.tmp"
    def fake_remove(path, *args, **kwargs):
        if Path(path) == target_path:
            raise OSError("Deletion didn't succeed")
        return original_remove(path, *args, **kwargs)
    mock_returned_value = MagicMock(side_effect=fake_remove)
    monkeypatch.setattr(os, "remove", mock_returned_value)
    handler.verify_the_baseline(monitorPath=tmp_path/"monitor.json", baselinePath=tmp_path/"baseline_auth.json", tar_path=folder, new_hash=newHashes, key_dir=temp_file)
    assert not (tmp_path / "monitor.json.tmp").exists()
    assert not (tmp_path / "baseline_auth.json.tmp").exists()
    assert (tmp_path / "monitor.json").exists()
    assert (tmp_path / "baseline_auth.json").exists()
    assert "Deletion didn't succeed" in caplog.text


def test_existing_baseline_valid_authentication(tmp_path): #Second time file running
    handler = SentinelHandler(tmp_path)
    folder_contains_secret = tmp_path / "secret"
    folder_contains_secret.mkdir()
    folder = tmp_path / "first"
    folder.mkdir()
    newHashes = {  # Update json already updates the hashes no need to create one or it will be a nested structure
        "test.txt": "abc342",
        "video.mp4": "vbe332"
    }
    test_the_function = handler.verify_the_baseline(monitorPath=tmp_path/"monitor.json", baselinePath=tmp_path/"baseline_auth.json", new_hash=newHashes, tar_path=folder, key_dir=folder_contains_secret)
    saved_secret_key = (folder_contains_secret / "secret.key").read_bytes()
    existing_json_first = tmp_path / "monitor.json"
    existing_json_second = tmp_path / "baseline_auth.json"
    load_previous_hmac = handler.load_hmac(baselinePath=tmp_path / "baseline_auth.json")
    load_existing_baseline = load_json(monitorPath=tmp_path/"monitor.json")
    generate_fresh_hmac = handler.generate_hmac(baseline=load_existing_baseline, secret_key=saved_secret_key)
    assert existing_json_first.exists()
    assert existing_json_second.exists()
    assert (folder_contains_secret / "secret.key").exists()
    assert hmac.compare_digest(load_previous_hmac, generate_fresh_hmac)
    assert test_the_function

def test_baseline_tampering_detection(tmp_path):
    handler = SentinelHandler(tmp_path)
    key_folder = tmp_path / "secret"
    key_folder.mkdir()
    folder = tmp_path / "first"
    folder.mkdir()
    existing_json_first = tmp_path / "monitor.json" #This only creates path label in the memory it does not
    existing_json_second = tmp_path / "baseline_auth.json"
    newHashes = {
        "test.txt" : "abc123",
        "video.mpv": "abd334"
    }
    handler.verify_the_baseline(
        monitorPath=existing_json_first,
        baselinePath=existing_json_second,
        new_hash=newHashes,
        tar_path=folder,
        key_dir=key_folder
    )
    data = load_json(existing_json_first)
    data["files"]["test.txt"] = str("1234567dfgnmpoigfds456789ijnb") #Modifying the hash value inside the monitor.json
    with open(existing_json_first, "w") as file:
        json.dump(data, file, indent=4)
    test_the_function = handler.verify_the_baseline(monitorPath= existing_json_first, baselinePath= existing_json_second, new_hash=newHashes, tar_path=folder, key_dir=key_folder)
    returnedBaseline = load_json(existing_json_first) #Updated modified baseline
    previousHmac = handler.load_hmac(baselinePath=existing_json_second)
    key_file = (key_folder / "secret.key").read_bytes()
    generate_fresh_hmac = handler.generate_hmac(baseline= returnedBaseline, secret_key= key_file)
    assert test_the_function is False
    assert not hmac.compare_digest(previousHmac, generate_fresh_hmac)

def test_missing_authentication_file(tmp_path):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    key_folder = tmp_path / "secret"
    key_folder.mkdir()
    first_json_file = tmp_path / "monitor.json"
    second_json_file = tmp_path / "baseline_auth.json"
    newHashes = {
        "test.txt": "abc123",
        "video.mpv": "abd334"
    }
    handler.verify_the_baseline(monitorPath=first_json_file, baselinePath= second_json_file, new_hash=newHashes, tar_path=folder, key_dir= key_folder)
    #Why called first? We're initializing the both json files inside the disk firs to prevent FileNotFoundError
    original_baseline = first_json_file.read_bytes()
    second_json_file.unlink(missing_ok=True) #Removes the file from the disk and returns True if the file is empty
    test_the_function = handler.verify_the_baseline(first_json_file, second_json_file, newHashes, folder, key_folder)
    assert test_the_function is False
    assert (key_folder / "secret.key").exists()
    assert original_baseline == first_json_file.read_bytes()
    assert (tmp_path / "monitor.json").exists()
    assert not (tmp_path / "baseline_auth.json").exists()

def test_missing_monitor_json_file(tmp_path):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    security_key = tmp_path / "secret"
    security_key.mkdir()
    first_json_file = tmp_path / "monitor.json"
    second_json_file = tmp_path / "baseline_auth.json"
    newHashes = {
        "test.txt" : "abc123",
        "video.mpv" : "xyz443"
    }
    handler.verify_the_baseline(monitorPath=first_json_file, baselinePath=second_json_file, new_hash=newHashes, tar_path=folder, key_dir=security_key)
    first_json_file.unlink(missing_ok=True)
    test_the_function = handler.verify_the_baseline(monitorPath=first_json_file, baselinePath=second_json_file, new_hash=newHashes, tar_path=folder, key_dir=security_key)
    assert test_the_function is False
    assert not (tmp_path / "monitor.json").exists()
    assert (security_key / "secret.key").exists()
    assert (tmp_path / "baseline_auth.json").exists()

def test_missing_key(tmp_path):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    security_key = tmp_path / "secret"
    security_key.mkdir()
    first_json_file = tmp_path / "monitor.json" #stays intacted
    second_json_file = tmp_path / "baseline_auth.json" #Stays intacted
    newHashes = {
        "test.txt": "abc123",
        "video.mpv": "xyz443"
    }
    key_file = security_key / "secret.key" #Secret key exists for the first time init
    handler.verify_the_baseline(monitorPath=first_json_file, baselinePath=second_json_file, new_hash=newHashes, tar_path=folder, key_dir=security_key)
    key_file.unlink(missing_ok=True) #Later deleted
    test_the_function = handler.verify_the_baseline(monitorPath=first_json_file, baselinePath=second_json_file, new_hash=newHashes, tar_path=folder, key_dir=security_key)
    assert test_the_function is False
    assert not (security_key / "secret.key").exists()
    assert (tmp_path / "monitor.json").exists()
    assert (tmp_path / "baseline_auth.json").exists()

def test_corrupted_json_file(tmp_path):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    security_key = tmp_path / "secret"
    security_key.mkdir()
    first_json_file = tmp_path / "monitor.json"
    second_json_file = tmp_path / "baseline_auth.json"
    newHashes = {
        "test.txt": "abc123",
        "video.mpv": "xyz443"
    }
    handler.verify_the_baseline(monitorPath = first_json_file, baselinePath= second_json_file, new_hash=newHashes, tar_path=folder, key_dir=security_key)
    first_json_file.write_text("") #Empty file raise error
    test_the_function = handler.verify_the_baseline(monitorPath = first_json_file, baselinePath= second_json_file, new_hash=newHashes, tar_path=folder, key_dir=security_key)
    assert test_the_function is False

def test_corrupted_authentication(tmp_path):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    security_key = tmp_path / "secret"
    security_key.mkdir()
    first_json_file = tmp_path / "monitor.json"
    second_json_file = tmp_path / "baseline_auth.json"
    newHashes = {
        "test.txt": "abc123",
        "video.mpv": "xyz443"
    }
    handler.verify_the_baseline(monitorPath = first_json_file, baselinePath= second_json_file, new_hash=newHashes, tar_path=folder, key_dir=security_key)
    second_json_file.write_text("") #corrupted the baseline authentication file
    test_the_function = handler.verify_the_baseline(monitorPath = first_json_file, baselinePath= second_json_file, new_hash=newHashes, tar_path=folder, key_dir=security_key)
    assert test_the_function is False

def test_invalid_hmac_value(tmp_path):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    security_key = tmp_path / "secret"
    security_key.mkdir()
    first_json_file = tmp_path / "monitor.json"
    second_json_file = tmp_path / "baseline_auth.json" #This one saves the hmac value, change it
    newHashes = {
        "test.txt": "abc123",
        "video.mpv": "xyz443"
    }
    handler.verify_the_baseline(monitorPath=first_json_file, baselinePath=second_json_file, new_hash=newHashes,tar_path=folder, key_dir=security_key)
    # data["hmac"] = "123456yhjkoiujhgfdsw3456789" #But this returns a string
    with open(second_json_file, "w") as file:
        json.dump({"hmac" : "123456yhjkoiujhgfdsw3456789"}, file, indent=4)
    test_the_function = handler.verify_the_baseline(monitorPath=first_json_file, baselinePath=second_json_file, new_hash=newHashes,tar_path=folder, key_dir=security_key)
    assert test_the_function is False

def test_wrong_secret_key_detection(tmp_path):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    security_key = tmp_path / "secret"
    security_key.mkdir()
    first_json_file = tmp_path / "monitor.json"  # stays intacted
    second_json_file = tmp_path / "baseline_auth.json"  # Stays intacted
    newHashes = {
        "test.txt": "abc123",
        "video.mpv": "xyz443"
    }
    handler.verify_the_baseline(monitorPath=first_json_file, baselinePath=second_json_file, new_hash=newHashes, tar_path=folder, key_dir=security_key)
    key_file = (security_key / "secret.key").read_bytes()  # Secret key exists for the first time init
    invalid_key = security_key / "secret.key"
    invalid_key.write_bytes(os.urandom(32))
    replacement_key = (security_key / "secret.key").read_bytes()
    test_function = handler.verify_the_baseline(monitorPath=first_json_file, baselinePath=second_json_file, new_hash=newHashes, tar_path=folder, key_dir=security_key)
    assert replacement_key != key_file #returns bytes
    assert test_function is False
    assert len(replacement_key) == len(key_file)

def test_startup_workflow_false(tmp_path, monkeypatch, capsys):
    mock_observer_cls = MagicMock() #Calls the mock observer instead of real one
    #Magic mock automatically creates mock instance when called
    monkeypatch.setattr(watcher.SentinelHandler, "verify_the_baseline", lambda *args, **kwargs: False) #Passing the class caused the lamda positional args as it considers self. too
    monkeypatch.setattr(watcher, "Observer", mock_observer_cls)
    returned_value = mock_observer_cls.return_value
    with pytest.raises(SystemExit):
        run_monitor(targeted_path=tmp_path)
    captured = capsys.readouterr() #Mistake: I was calling the capsys before calling the method, Used to capture and inspect text in your code
    returned_value.start.assert_not_called() #Checks whether .start() was ever called on the mock observer
    mock_observer_cls.assert_called_once()
    assert "ALERT: Authentication Failed" in captured.out

def test_successful_auth_workflow_true(tmp_path, monkeypatch):
    mock_observer_cls = MagicMock()
    tar_dir = tmp_path / "first"
    tar_dir.mkdir()
    file = tar_dir / "first.txt"
    file.write_text("Hello World")
    monkeypatch.setattr(watcher.SentinelHandler, "verify_the_baseline", lambda *args, **kwargs: True)

    monkeypatch.setattr(watcher, "Observer", lambda: mock_observer_cls) #Replaces the Observer in watcher in my 'monitor.py' to MagicMock
    monkeypatch.setattr("builtins.input", lambda _: "n")
    monkeypatch.setattr(time, "sleep", MagicMock(side_effect=KeyboardInterrupt))
    # Creating a mock
    fake_mock_result = ( #Returns tuple whenever the mock is called
        {"first.txt" : "abc1234"},
        [],
        []
    )
    mock_scan = MagicMock(return_value = fake_mock_result)
    monkeypatch.setattr(watcher, "folderScan", mock_scan)

    fake_mock_json_load = {
        "folder_path" : str(tar_dir),
        "files" : {
            "test.txt" : "abc1234"
        }
    }
    mock_json_load = MagicMock(return_value=fake_mock_json_load) #Returns dict whenever the mock is called
    monkeypatch.setattr(watcher, "load_json", mock_json_load) #watcher.load_json is patched because that's where run_monitor() looks up the function.
    #run_monitor() will extract "files" dictionary from your fake baseline

    comparison_mock = MagicMock() #Check whether the function was called
    monkeypatch.setattr(watcher, "comparison", comparison_mock)

    watcher.run_monitor(tar_dir) #remember to pass the folder as a string
    actual_handler = mock_observer_cls.schedule.call_args.args[0] #This calls the args position which was assigned in the schedule
    mock_observer_cls.schedule.assert_called_once_with(actual_handler, path=tar_dir, recursive=True) #Schedule the observer
    assert isinstance(actual_handler, SentinelHandler)
    assert actual_handler.targeted_path == tar_dir #Remember : Pass the folder as a Path object
    mock_json_load.assert_called_once_with(monitorPath="monitor.json")
    comparison_mock.assert_called_once_with({"first.txt" : "abc1234"},
                                             [],
                                            {"test.txt" : "abc1234"})
    mock_observer_cls.start.assert_called_once() #Starts the observer
    mock_observer_cls.stop.assert_called_once()
    mock_observer_cls.join.assert_called_once()
    mock_scan.assert_called_once_with(tar_dir)

def testing_none_condition(tmp_path, monkeypatch):
    mock_observer_cls = MagicMock() #initializing the magic mock
    folder = tmp_path / "first"
    folder.mkdir()
    file = folder / "test.txt"
    file.write_text("Hello World")
#     Forcing my function to return None
    """This verifies that the "verify_the_baseline" exists in 
    watcher.SentinelHandler, temp swaps out for the lambda 
    created across the test and then automatically restores itself after the test ends"""

    #Returns different value on each successive calls
    mock_func = MagicMock(side_effect=[None, True]) #Either None or True
    monkeypatch.setattr(watcher.SentinelHandler, "verify_the_baseline", mock_func) #Calls the function 2 times
    monkeypatch.setattr(watcher, "Observer", lambda: mock_observer_cls) #Replaces 'Observer' with MagicMock
#     Mock the folder scan
    mock_folder_scan = (
        {"first.txt" : "abcd1234"},
        [],
        []
    )
    mock_scan = MagicMock(return_value= mock_folder_scan)
    monkeypatch.setattr(watcher, "folderScan", mock_scan)

    monkeypatch.setattr(time, "sleep", MagicMock(side_effect=KeyboardInterrupt))
    #Call the function
    watcher.run_monitor(str(folder))

    #List of scan to assert the working
    first_scan = mock_func.call_args_list[0]
    second_scan = mock_func.call_args_list[1]

    #We want the actual instance passed to the observer, go to the Observer class it's observing get the first arg from schedule()
    #Pulling out the instance from the class SentinelHandler
    actual_handler = mock_observer_cls.schedule.call_args.args[0]
    #Starts the observer
    mock_observer_cls.schedule.assert_called_once_with(actual_handler, path=str(folder), recursive=True)

    assert isinstance(actual_handler, SentinelHandler)

    #Cross verifying if the list contains None first followed by True
    assert first_scan.kwargs["new_hash"] is None #Checking if the first run return None
    assert second_scan.kwargs["new_hash"] == {"first.txt" : "abcd1234"} #Second run contains new hash
    assert mock_func.call_count == 2 #Cross checking the count
    assert actual_handler.current_hashes == {"first.txt" : "abcd1234"} #Does our current hashes contains this as in their dict
    mock_scan.assert_called_once_with(str(folder)) #folderScan() called exactly once
    mock_observer_cls.start.assert_called_once() #whether observer starts
    mock_observer_cls.stop.assert_called_once() #whether observer sops
    mock_observer_cls.join.assert_called_once() #Whether observer joins

def test_initialization_failure_path(tmp_path, monkeypatch):
    mock_observer_cls = MagicMock()
    folder = tmp_path / "first"
    folder.mkdir()
    file = folder / "test.txt"

    mock_scan = MagicMock(side_effect=[None, False])
    monkeypatch.setattr(watcher.SentinelHandler, "verify_the_baseline", mock_scan)
#     Replacing the observer with the MagicMock
    monkeypatch.setattr(watcher, "Observer",lambda: mock_observer_cls)

    #Folder scanning mock
    mock_folder_scan = (
        {"test.txt" : "abcd1234"},
        [],
        []
    )
    mock_folder_scan_return_value = MagicMock(return_value= mock_folder_scan)
    monkeypatch.setattr(watcher, "folderScan", mock_folder_scan_return_value)
    with pytest.raises(SystemExit):
        run_monitor(targeted_path=str(folder))
    first_scan = mock_scan.call_args_list[0]
    second_scan = mock_scan.call_args_list[1]

    assert mock_scan.call_count == 2
    assert first_scan.kwargs["new_hash"] is None #First call should return None
    assert second_scan.kwargs["new_hash"] == {"test.txt" : "abcd1234"}
    mock_folder_scan_return_value.assert_called_once_with(str(folder))
    mock_observer_cls.start.assert_not_called()
    mock_observer_cls.stop.assert_not_called()
    mock_observer_cls.schedule.assert_not_called()
    mock_observer_cls.join.assert_not_called()

def test_transient_file_true(tmp_path):
    temp_file = tmp_path / "temp_file.org"
    temp_file_2 = tmp_path / ".gdot-temp_file"
    temp_file_name = temp_file.name
    temp_file_name_2 = temp_file_2.name
    suffix, prefix = (".org",), (".gdot-",)
    assert temp_file_name == "temp_file.org"
    assert temp_file_name.endswith(suffix)
    assert temp_file_name_2.startswith(prefix)

def test_transient_file_false(tmp_path):
    temp_file = tmp_path / "temp_file"
    temp_file_2 = tmp_path / "fixed_temp_file"
    temp_file_name = temp_file.name
    temp_file_name_2 = temp_file_2.name
    suffix, prefix = (".org",), (".gdot-",)
    assert temp_file_name == "temp_file"
    assert not temp_file_name.endswith(suffix)
    assert not temp_file_name_2.startswith(prefix)


def test_on_created_excluded_extension_folders(tmp_path):
    handler = SentinelHandler(tmp_path)
    temp_file = tmp_path / "first"
    temp_file.mkdir()
    event = DirCreatedEvent(str(temp_file))
    assert handler.on_created(event) is None

def test_on_created_excluded_extension_file(tmp_path, capsys):
    # Prints the message, then exits. Doesn't debounce
    handler = SentinelHandler(tmp_path)
    handler.excluded_extension = [".txt"]
    handler.debounce_file = MagicMock()
    temp_file_inside_folder = tmp_path / "first_temp.txt"

    event = FileCreatedEvent(src_path=str(temp_file_inside_folder))
    handler.on_created(event=event)
    captured = capsys.readouterr()

    assert f"File created: {event.src_path}" in captured.out
    handler.debounce_file.assert_not_called()

def test_on_created_ignores_transient_file(tmp_path, capsys):
    handler = SentinelHandler(tmp_path)
    handler.excluded_extension = [".txt"]
    handler.debounce_file = MagicMock()

    #Use the original extension for exclusion
    transient_file = tmp_path / "temp_file.kate-swp" #Since this will return True the below method will not run and the output will be empty string
    event = FileCreatedEvent(src_path=str(transient_file))


    handler.on_created(event=event)
    captured = capsys.readouterr()

    assert captured.out == ""
    handler.debounce_file.assert_not_called()



def test_on_created_excluded_extension_file_with_debounce(tmp_path, capsys):
    handler = SentinelHandler(tmp_path)
    handler.excluded_extension = [".tmp"] #Changing the extension worked
    # Without changing the isExcluded returned True which didnt call the debounce to check if the debounce works, change the extension
    handler.debounce_file = MagicMock()
    temp_file = tmp_path / "first.txt"

    event = FileCreatedEvent(src_path=str(temp_file))
    handler.on_created(event)
    captured = capsys.readouterr()

    assert f"File created: {event.src_path}" in captured.out
    handler.debounce_file.assert_called_once_with(event.src_path)

def test_on_modified_ignores_transient_file(tmp_path, capsys):
    handler = SentinelHandler(tmp_path)
    handler.excluded_extension = [".tmp"]
    handler.debounce_file = MagicMock()
    temp_file = tmp_path / ".goutputstream-fake_temp"

    event = FileModifiedEvent(src_path=str(temp_file))
    handler.on_modified(event=event)
    captured = capsys.readouterr()

    assert captured.out == ""
    handler.debounce_file.assert_not_called()

def test_on_modified_allowed_file_modification(tmp_path, capsys):
    handler = SentinelHandler(tmp_path)
    handler.excluded_extension = [".tmp"]
    handler.debounce_file = MagicMock()
    temp_file = tmp_path / "test.txt"

    event = FileModifiedEvent(src_path=str(temp_file))
    handler.on_modified(event)
    captured = capsys.readouterr()
    assert f"File modified: {event.src_path}" in captured.out
    handler.debounce_file.assert_called_once()
    handler.debounce_file.assert_called_once_with(event.src_path)

def test_on_modified_not_allowed_file_modify(tmp_path):
    handler = SentinelHandler(tmp_path)
    handler.excluded_extension = [".txt"]
    handler.debounce_file = MagicMock() #Mocking the debounce file
    temp_file = tmp_path / "first.txt"

    event = FileModifiedEvent(src_path=str(temp_file))
    handler.on_modified(event)
    handler.debounce_file.assert_not_called()

def test_on_deleted_ignore_transient_file(tmp_path, capsys):
    handler = SentinelHandler(tmp_path)
    mock_timer = MagicMock()
    temp_file = tmp_path / ".goutputstream-fake_temp"
    event = FileDeletedEvent(src_path=str(temp_file))
    handler.timers = {event.src_path : mock_timer}
    handler.folder_path = tmp_path.resolve()
    handler.current_hashes = {str(".goutputstream-fake_temp") : "abcd12345"}
    handler.on_deleted(event=event)
    captured = capsys.readouterr()

    assert captured.out == ""
    mock_timer.cancel.assert_not_called()
    assert ".goutputstream-fake_temp" in handler.current_hashes

def test_on_deleted_files(tmp_path, capsys):
    handler = SentinelHandler(tmp_path)
    mock_timer = MagicMock()
    temp_file = tmp_path / "test.txt"
    event = FileDeletedEvent(src_path=str(temp_file))
    handler.timers = {event.src_path : mock_timer}
    handler.folder_path = tmp_path.resolve()
    handler.current_hashes = {str("test.txt") : "abcd1234"}
    handler.on_deleted(event)
    captured = capsys.readouterr()
    assert not "test.txt" in handler.current_hashes
    #Assert cancelled called once only
    mock_timer.cancel.assert_called_once()
    assert event.src_path not in handler.timers
    assert f"File deleted: {event.src_path}" in captured.out

def test_no_pending_time_scenario(tmp_path, capsys):
    handler = SentinelHandler(tmp_path)
    temp_file = tmp_path / "test.txt"
    event = FileDeletedEvent(src_path=str(temp_file))
    handler.current_hashes = {str("test.txt") : "abcd1234"}
    handler.on_deleted(event)
    captured = capsys.readouterr()
    assert "test.txt" not in handler.current_hashes
    assert f"File deleted: {event.src_path}" in captured.out


def test_on_moved_folder_exclusion(tmp_path):
    handler = SentinelHandler(tmp_path)
    folder = tmp_path / "first"
    folder.mkdir()
    event = DirMovedEvent(src_path=str(folder))
    assert handler.on_moved(event) is None

def test_moving_a_file_to_allowed_extension(tmp_path, capsys):
    handler = SentinelHandler(tmp_path)
    handler.debounce_file = MagicMock()
    handler.excluded_extension = [".tmp"]
    mock_timer = MagicMock()
    old_file = tmp_path / "first.txt"
    new_file = tmp_path / "second.txt"

    event = FileMovedEvent(src_path=str(old_file), dest_path=str(new_file))
    handler.timers = {event.src_path : mock_timer}
    handler.folder_path = tmp_path.resolve()
    handler.current_hashes = {str("first.txt") : "abcd1234"}
    handler.on_moved(event)
    captured = capsys.readouterr()
    assert f"Old Path: {event.src_path}" in captured.out
    assert f"New Path: {event.dest_path}" in captured.out

    handler.debounce_file.assert_called_once_with(event.dest_path) #or str(tmp_path/"second.txt")
    mock_timer.cancel.assert_called_once()
    assert "first.txt" not in handler.current_hashes

def test_on_moved_file_exclusion(tmp_path, capsys):
    handler = SentinelHandler(tmp_path)
    handler.debounce_file = MagicMock()
    mock_timer = MagicMock()
    handler.excluded_extension = [".tmp"] #Add the file extension which i already set as excluded
    old_file = tmp_path / "first.txt" #This is an absolute path, im converting this to relative. In relative I'll use file's name
    new_file = tmp_path / "second.tmp"
    event = FileMovedEvent(src_path=str(old_file), dest_path=str(new_file))
    handler.timers = {event.src_path : mock_timer}
    handler.folder_path = tmp_path.resolve()
    handler.current_hashes = {str("first.txt") : "abcd1234"}
    returned = handler.on_moved(event)
    captured = capsys.readouterr()
    assert f"Old Path: {event.src_path}" in captured.out
    assert f"New Path: {event.dest_path}" in captured.out
    mock_timer.cancel.assert_called_once() #I canceled one time if the path exists in the timer
    assert event.src_path not in handler.timers #the method pops if the src_path is not in the timer
    assert "first.txt" not in handler.current_hashes #Current hash should be removed from my relative path
    assert returned is None #If my dest contains an excluded extension it returns None
    handler.debounce_file.assert_not_called()

def test_normal_to_temp_transient_on_moved(tmp_path):
    handler = SentinelHandler(tmp_path)
    mock_timer = MagicMock()
    handler.debounce_file = MagicMock()
    temp_src_file = tmp_path / "first.txt"
    temp_dest_file = tmp_path / "second.kate-swp"
    event = FileMovedEvent(src_path=str(temp_src_file), dest_path=str(temp_dest_file))
    handler.timers = {event.src_path : mock_timer}
    handler.folder_path = tmp_path.resolve()
    handler.current_hashes = {str("first.txt") : "abcd1234"}
    handler.on_moved(event=event)

    assert "first.txt" in handler.current_hashes
    mock_timer.cancel.assert_not_called() #If the file is moving from normal -> temp, then the file will stay and not update, the time will not be canceled
    handler.debounce_file.assert_not_called()

def test_temp_to_normal_transient_on_moved(tmp_path, capsys):
    handler = SentinelHandler(tmp_path)
    handler.debounce_file = MagicMock()
    mock_timer = MagicMock()
    src_temp_file = tmp_path / ".goutputstream-first_temp"
    dest_temp_file = tmp_path / "second.pdf"
    event = FileMovedEvent(src_path=str(src_temp_file), dest_path=str(dest_temp_file))
    handler.timers = {event.src_path : mock_timer}
    handler.folder_path = tmp_path.resolve()
    handler.current_hashes = {str(".goutputstream-first_temp") : "abcd1234"}
    handler.on_moved(event)
    captured = capsys.readouterr()

    assert ".goutputstream-first_temp" not in handler.current_hashes #Temp shouldn't be inside the hash
    mock_timer.cancel.assert_called_once() #Removing and calling cancel() for the temp file once
    assert f"File modified: {event.dest_path}" in captured.out #File modified was caught in it.
    handler.debounce_file.assert_called_once_with(event.dest_path) #Debounce called once for normal file

def test_temp_to_temp_transient_on_moved(tmp_path, capsys):
    handler = SentinelHandler(tmp_path)
    mock_timer = MagicMock()
    handler.debounce_file = MagicMock()
    src_temp_file = tmp_path / ".goutputstream-first_temp"
    dest_temp_file = tmp_path / "second.kate-swp"
    event = FileMovedEvent(src_path=str(src_temp_file), dest_path=str(dest_temp_file))
    handler.timers = {event.src_path : mock_timer, #Both the src and dest path shouldn't exist
                      event.dest_path : mock_timer}
    handler.folder_path = tmp_path.resolve() #Makes the temp path as absolute
    handler.current_hashes = {str(".goutputstream-first_temp") : "abcd1234",
                              str("second.kate-swp") : "xyz3312"}
    handler.on_moved(event=event)

    captured = capsys.readouterr()
    assert ".goutputstream-first_temp" not in handler.current_hashes
    assert "second.kate-swp" not in handler.current_hashes
    assert mock_timer.cancel.call_count == 2 #Cancel called twice
    handler.debounce_file.assert_not_called()
    assert event.src_path not in handler.timers
    assert event.dest_path not in handler.timers
    assert captured.out is ""