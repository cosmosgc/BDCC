extends TranslatorBase

# Offline Argos Translate bridge.
# Argos Translate is an external Python application; the model itself is copied
# from the project into user:// on first use when the project is exported.

var executablePath:String = ""
const MODEL_RESOURCE_PATH:String = "res://Argos/translate-en_pb-1_9.argosmodel"
const MODEL_CACHE_PATH:String = "user://argos/translate-en_pb-1_9.argosmodel"
const MODEL_INSTALLED_MARKER:String = "user://argos/translate-en_pb-1_9.installed"

func _ready():
	id = "argos"
	setup()

func setup():
	executablePath = findPythonExecutable()
	if(executablePath.empty()):
		return
	var importOutput:Array = []
	if(OS.execute(executablePath, ["-c", "import argostranslate"], true, importOutput, false) != 0):
		executablePath = ""
		return
	installBundledModel()

func canTranslate():
	return !executablePath.empty()

func translate(targetLanguage, inputText):
	var theResult:Dictionary = {
		"error": false,
		"success": false,
		"errorMessage": "No error message provided",
		"resultText": inputText,
	}
	if(targetLanguage != "pt-BR" && targetLanguage != "pb"):
		theResult["error"] = true
		theResult["errorMessage"] = "Argos model only supports pt-BR"
		return theResult
	if(executablePath.empty()):
		theResult["error"] = true
		theResult["errorMessage"] = "argos-translate was not found"
		return theResult

	var output:Array = []
	var exitCode:int = OS.execute(executablePath, [
		"-c", "from argostranslate import cli; cli.main()",
		"--from-lang", "en",
		"--to-lang", "pb",
		inputText
	], true, output, false)
	if(exitCode != 0 || output.empty()):
		theResult["error"] = true
		theResult["errorMessage"] = "Argos Translate failed with exit code "+str(exitCode)
		return theResult

	theResult["success"] = true
	theResult["resultText"] = Util.join(output, "\n").strip_edges()
	return theResult

func getName():
	return "Argos (offline)"

func findPythonExecutable() -> String:
	var configuredPath:String = OS.get_environment("BDCC_ARGOS_PYTHON")
	if(!configuredPath.empty() && File.new().file_exists(configuredPath)):
		return configuredPath

	var command:String = "where.exe" if OS.get_name() == "Windows" else "which"
	var commandName:String = "python.exe" if OS.get_name() == "Windows" else "python3"
	var output:Array = []
	var exitCode:int = OS.execute(command, [commandName], true, output, false)
	if(exitCode == 0 && !output.empty()):
		var foundPath:String = str(output[0]).strip_edges()
		if(File.new().file_exists(foundPath)):
			return foundPath
		# The command is still executable through PATH even when its resolved
		# path is not accepted by File.file_exists on Windows.
		return commandName
	return ""

func installBundledModel():
	var marker := File.new()
	if(marker.file_exists(MODEL_INSTALLED_MARKER)):
		return

	var resourceFile := File.new()
	if(!resourceFile.file_exists(MODEL_RESOURCE_PATH)):
		return

	var modelDirectory := Directory.new()
	modelDirectory.make_dir_recursive("user://argos")
	var cachedModelPath:String = ProjectSettings.globalize_path(MODEL_CACHE_PATH)
	if(!File.new().file_exists(MODEL_CACHE_PATH)):
		if(resourceFile.open(MODEL_RESOURCE_PATH, File.READ) != OK):
			return
		var cachedModel := File.new()
		if(cachedModel.open(MODEL_CACHE_PATH, File.WRITE) != OK):
			resourceFile.close()
			return
		cachedModel.store_buffer(resourceFile.get_buffer(resourceFile.get_len()))
		cachedModel.close()
		resourceFile.close()

	var pythonPath:String = findPythonExecutable()
	if(pythonPath.empty()):
		return

	var escapedPath:String = cachedModelPath.replace("\\", "\\\\").replace("'", "\\'")
	var installCode:String = "from argostranslate import package; package.install_from_path(r'"+escapedPath+"')"
	var output:Array = []
	var exitCode:int = OS.execute(pythonPath, ["-c", installCode], true, output, true)
	if(exitCode == 0):
		var markerFile := File.new()
		if(markerFile.open(MODEL_INSTALLED_MARKER, File.WRITE) == OK):
			markerFile.store_line("installed")
			markerFile.close()
