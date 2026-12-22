extends Node

const DEBUG_TRANSLATION := false # Set to true to get debug text printed into the console

signal translator_recreated

var targetLanguage:String = "pt-BR"
var shouldBeTranslating:bool = true
var manualTranslateButton:bool = false
var shouldTranslateButtons:bool = true
var shouldKeepBBTags:bool = true
var translationCache:Dictionary = {}
var pendingTranslations:Dictionary = {}
const TRANSLATION_CONFIG_VERSION:int = 3

var translators:Array = []
var translatorIDS:Array = ["argos", "yandex", "deeplv2", "google", "googlegtx", "googlebatch"] #, "bing", "papago"

var hadToUseFallback:bool = false
var statusText:String = ""

func _ready():
	loadFromFile()
	loadBundledCache()
	setTargetLanguage(targetLanguage)
	#addTranslator("deepl") # Doesn't work anymore :(
	recreateTranslatorIfNeeded()
	setShouldTranslate(shouldBeTranslating)
	# Create the configuration/cache file even before the first successful translation.
	saveToFile()
	indexAllProjectText()
	#call_deferred("doTest")
	
func doTest():
	var theTr := GoogleGTXTranslator.new()
	theTr.translate("fr", "Meow")

func createTranslator(translatorID):
	if(translatorID == "google"):
		return GoogleTranslator.new()
	if(translatorID == "googlebatch"):
		return GoogleBatchTranslator.new()
	if(translatorID == "deepl"):
		return DeepLTranslator.new()
	if(translatorID == "papago"):
		return PapagoTranslate.new()
	if(translatorID == "bing"):
		return MicrosoftTranslator.new()
	if(translatorID == "deeplv2"):
		return DeepLTranslatorV2.new()
	if(translatorID == "yandex"):
		return YandexTranslator.new()
	if(translatorID == "googlegtx"):
		return GoogleGTXTranslator.new()
	if(translatorID == "argos"):
		return load("res://Util/AutoTranslation/Translators/ArgosTranslator.gd").new()
	return null
	
func setTargetLanguage(tl):
	if(!TranslationLanguage.languageExists(tl)):
		printerr("Bad language "+str(tl))
		return
	
	targetLanguage = tl

func getTargetLanguage():
	return targetLanguage
	
func moveUpTranslator(id):
	if id == 0:
		return
	var modified = translators.pop_at(id)
	translators.insert(id - 1, modified)
	modified = translatorIDS.pop_at(id)
	translatorIDS.insert(id - 1, modified)

func moveDownTranslator(id):
	if id == len(translators) - 1:
		return
	var modified = translators.pop_at(id)
	translators.insert(id + 1, modified)
	modified = translatorIDS.pop_at(id)
	translatorIDS.insert(id + 1, modified)

func addTranslator(translatorID):
	translatorIDS.append(translatorID)
	if(shouldBeTranslating):
		var newTranslator = createTranslator(translatorID)
		if(newTranslator == null):
			return
		add_child(newTranslator)
		translators.append(newTranslator)


func recreateTranslatorIfNeeded():
	if(!shouldBeTranslating && translators.size() > 0):
		for translator in translators:
			translator.queue_free()
		translators.clear()
	
	if(shouldBeTranslating && translators.size() == 0):
		for translatorID in translatorIDS:
			var newTranslator = createTranslator(translatorID)
			if(newTranslator == null):
				continue
			add_child(newTranslator)
			translators.append(newTranslator)
	
	emit_signal("translator_recreated")

func shouldTranslate():
	return shouldBeTranslating

func setShouldTranslate(newtranslate):
	shouldBeTranslating = newtranslate
	recreateTranslatorIfNeeded()

func shouldHaveManualTranslateButton():
	return manualTranslateButton

func setManualTransalteButton(newb):
	manualTranslateButton = newb

func lookupCachedSource(source:String):
	# Source calls such as saynn append whitespace absent from the extracted key.
	# Never use substring replacement: tokens and character names must stay intact.
	var candidates:Array = [source]
	var stripped:String = source.strip_edges()
	if(stripped != source && !stripped.empty()):
		candidates.append(stripped)
	for candidate in candidates:
		var key:String = targetLanguage + "\n" + candidate
		var value = null
		if(pendingTranslations.has(key) && str(pendingTranslations[key]) != candidate):
			value = str(pendingTranslations[key])
		elif(translationCache.has(key) && str(translationCache[key]) != candidate):
			value = str(translationCache[key])
		if(value != null):
			if(candidate == source):
				return value
			var start:int = source.find(stripped)
			return source.substr(0, start) + value + source.substr(start + stripped.length())
	return null

func translateDict(_textsByID:Dictionary) -> Dictionary:
	var result:Dictionary = {}
	var textsToTranslate:Dictionary = {}

	for theID in _textsByID:
		var originalText:String = str(_textsByID[theID])
		var cacheKey:String = targetLanguage + "\n" + originalText
		if(translationCache.has(cacheKey)):
			result[theID] = translationCache[cacheKey]
		elif(pendingTranslations.has(cacheKey) && str(pendingTranslations[cacheKey]) != originalText):
			# A value edited manually in pendingTranslations is treated as a translation.
			result[theID] = pendingTranslations[cacheKey]
		else:
			textsToTranslate[theID] = originalText
			pendingTranslations[cacheKey] = originalText

	if(textsToTranslate.empty()):
		return result

	# Record pending source texts immediately, so offline play still builds an index.
	saveToFile()

	var theBigText:String = ""
	var _idRemap:Dictionary = {}
	var _idIndx:int = 0

	for theID in textsToTranslate:
		var _theGenID:String = "[["+str(_idIndx)+"]]"
		_idIndx += 1
		_idRemap[_theGenID] = theID
		
		var theIDText:String = textsToTranslate[theID]
		
		if(!theBigText.empty()):
			theBigText += "\n\n"
		theBigText += _theGenID + "\n" + theIDText + "\n" + "[[]]"
	
	var theTranslatedText:String = yield(translate(theBigText), "completed")
	if(theTranslatedText.empty()):
		Log.printerr("Translator failed to translate")
		for theID in textsToTranslate:
			result[theID] = textsToTranslate[theID]
		return result
	
	var theSplitByLines:Array = theTranslatedText.split("\n")
	var currentID:String = ""
	var savedLines:Array = []
	for theLine in theSplitByLines:
		if(theLine.begins_with("[[")):
			theLine = theLine.strip_edges()
			if(_idRemap.has(theLine.strip_edges())):
				if(currentID.empty()):
					currentID = _idRemap[theLine]
			elif(theLine == "[[]]"):
				result[currentID] = Util.join(savedLines, "\n")
				currentID = ""
				savedLines.clear()
		elif(!currentID.empty()):
			savedLines.append(theLine)

	if(result.size() != textsToTranslate.size()):
		Log.printerr("Something went wrong during translation")
		for theID in textsToTranslate:
			if(!result.has(theID)):
				result[theID] = textsToTranslate[theID]

	if(shouldBeTranslating && translators.size() > 0 && !statusText.empty()):
		for theID in textsToTranslate:
			var cacheKey:String = targetLanguage + "\n" + str(textsToTranslate[theID])
			translationCache[cacheKey] = str(result[theID])
			pendingTranslations.erase(cacheKey)

		# Keep translations available for offline play after they have been fetched once.
		saveToFile()
	
	return result

func indexDict(_textsByID:Dictionary):
	var changed:bool = false
	for theID in _textsByID:
		var originalText:String = str(_textsByID[theID])
		if(originalText.empty()):
			continue
		var cacheKey:String = targetLanguage + "\n" + originalText
		if(!translationCache.has(cacheKey) && !pendingTranslations.has(cacheKey)):
			pendingTranslations[cacheKey] = originalText
			changed = true
	if(changed):
		saveToFile()

func indexAllProjectText():
	var indexedTexts:Dictionary = {}
	collectProjectText("res://", indexedTexts)
	indexDict(indexedTexts)

func collectProjectText(folderPath:String, indexedTexts:Dictionary):
	var directory := Directory.new()
	if(directory.open(folderPath) != OK):
		return
	directory.list_dir_begin(true, true)
	var fileName:String = directory.get_next()
	while(!fileName.empty()):
		var filePath:String = folderPath + fileName
		if(directory.current_is_dir()):
			collectProjectText(filePath + "/", indexedTexts)
		elif(fileName.ends_with(".tscn")):
			collectSceneText(filePath, indexedTexts)
		fileName = directory.get_next()
	directory.list_dir_end()

func collectSceneText(filePath:String, indexedTexts:Dictionary):
	var sceneFile := File.new()
	if(sceneFile.open(filePath, File.READ) != OK):
		return
	var lineNumber:int = 0
	var visibleProperties:Array = [
		"text", "bbcode_text", "hint_tooltip", "myTooltipDesc",
		"dialog_text", "window_title", "placeholder_text"
	]
	while(!sceneFile.eof_reached()):
		var line:String = sceneFile.get_line()
		lineNumber += 1
		var equalsPosition:int = line.find("=")
		if(equalsPosition < 0):
			continue
		var propertyName:String = line.substr(0, equalsPosition).strip_edges()
		if(!visibleProperties.has(propertyName)):
			continue
		var valueText:String = line.substr(equalsPosition + 1).strip_edges()
		if(!valueText.begins_with("\"")):
			continue
		var parsedValue = parse_json(valueText)
		if(parsedValue is String && !parsedValue.empty()):
			indexedTexts[filePath + ":" + str(lineNumber)] = parsedValue
	sceneFile.close()

func translate(inputText:String) -> String:
	if(DEBUG_TRANSLATION):
		print(" == SENT TO TRANSLATOR ==")
		print(inputText)
		print(" == END ==")
	
	statusText = ""
	hadToUseFallback = false
	if(!shouldBeTranslating || translators.size() == 0):
		return inputText
		
	#var hadFails = false
	var usedTranslators = []
	var usedTranslatorsNames:Array = []
	var theResultedArray = []
	var splittedText = splitByNewLinesAndSize(inputText, 4000)
	var amountOfTexts = splittedText.size()
	var _i = 0
	for theText in splittedText:
		var theFinalResult = null
		for translator in translators:
			if(!translator.canTranslate()):
				continue
			if(!usedTranslators.has(translator)):
				usedTranslators.append(translator)
			var theResult = translator.translateFinal(targetLanguage, theText)
			if(theResult is GDScriptFunctionState):
				theResult = yield(theResult, "completed")
			if(theResult == null || !(theResult is Dictionary) || !(theResult.has("success")) || !theResult["success"]):
				if(DEBUG_TRANSLATION):
					printerr(translator.id+" RETURNED BAD RESULT: "+str(theResult))
				usedTranslatorsNames.append(translator.id+"(err)")
				continue
			if(translator.id == "googlebatch"):
				hadToUseFallback = true
			theFinalResult = theResult
			usedTranslatorsNames.append(translator.id)
			#print("Used "+translator.id)
			break

		if(theFinalResult == null):
			for translator in usedTranslators:
				translator.afterTranslate()
			return inputText
		theResultedArray.append(theFinalResult["resultText"])
		
		_i += 1
		if(_i < amountOfTexts):
			yield(get_tree().create_timer(2.0), "timeout")
	
	if(theResultedArray.size() == 0):
		for translator in usedTranslators:
			translator.afterTranslate()
		return inputText
	
	for translator in usedTranslators:
		translator.afterTranslate()
		
	if(DEBUG_TRANSLATION):
		print(" == USED TRANSLATORS ==")
		for translator in usedTranslators:
			print(translator.id)
		print(" == RECEIVED ==")
		for theLine in theResultedArray:
			print(theLine)
		print(" == END ==")
	
	statusText = Util.join(usedTranslatorsNames, ",")
	return join(theResultedArray, "\n")

func splitBySize(inputText:String, maxSize):
	var result = []
	var _i = 0
	var inputLen = inputText.length()
	while(_i < inputLen):
		var toRead = maxSize
		var leftToRead = inputLen - _i
		if(leftToRead < toRead):
			toRead = leftToRead
		
		var newText = inputText.substr(_i, toRead)
		result.append(newText)
		_i += toRead
	return result

func splitByNewLinesAndSize(inputText:String, maxSize):
	var paragraphs = inputText.split("\n")
	
	var result = []
	var currentText = ""
	for par in paragraphs:
		if(currentText != ""):
			currentText += "\n"
		currentText += par
		
		if(currentText.length() > maxSize):
			result.append(currentText)
			currentText = ""
	
	if(currentText != ""):
		result.append(currentText)
	
	return result

static func join(arr: Array, separator: String = "") -> String:
	var output = ""
	for s in arr:
		output += str(s) + separator
	output = output.left( output.length() - separator.length() )
	return output

func saveData():
	return {
		"configVersion": TRANSLATION_CONFIG_VERSION,
		"targetLanguage": targetLanguage,
		"shouldBeTranslating": shouldBeTranslating,
		"manualTranslateButton": manualTranslateButton,
		"shouldTranslateButtons": shouldTranslateButtons,
		"translatorIDS": translatorIDS,
		"shouldKeepBBTags": shouldKeepBBTags,
		"translationCache": translationCache,
		"pendingTranslations": pendingTranslations,
	}

func loadData(data):
	var loadedConfigVersion:int = int(SAVE.loadVar(data, "configVersion", 0))
	targetLanguage = SAVE.loadVar(data, "targetLanguage", "pt-BR")
	var migrateLegacyDefaults:bool = loadedConfigVersion == 0 && targetLanguage == "de"
	# The old default was German. Migrate old cache files to the project's pt-BR default.
	if(loadedConfigVersion < TRANSLATION_CONFIG_VERSION && targetLanguage == "de"):
		targetLanguage = "pt-BR"
	shouldBeTranslating = SAVE.loadVar(data, "shouldBeTranslating", true)
	# The old default also had automatic translation disabled. Argos is offline,
	# so enable it when migrating that legacy configuration.
	if(migrateLegacyDefaults):
		shouldBeTranslating = true
	manualTranslateButton = SAVE.loadVar(data, "manualTranslateButton", false)
	shouldTranslateButtons = SAVE.loadVar(data, "shouldTranslateButtons", true)
	shouldKeepBBTags = SAVE.loadVar(data, "shouldKeepBBTags", true)
	translationCache = SAVE.loadVar(data, "translationCache", {})
	pendingTranslations = SAVE.loadVar(data, "pendingTranslations", {})
	
	var loadedTranslatorIDS:Array = SAVE.loadVar(data, "translatorIDS", [])
	var defaultList:Array = translatorIDS.duplicate()
	
	var newTranslatorIDS:Array = []
	
	for loadedID in loadedTranslatorIDS:
		if(!defaultList.has(loadedID)): # Skip any translator that we don't have (anymore)
			continue
		newTranslatorIDS.append(loadedID)
	
	for defaultID in defaultList:
		if(newTranslatorIDS.has(defaultID)):
			continue
		newTranslatorIDS.append(defaultID) # Add new translators to the end of the list
	
	translatorIDS = newTranslatorIDS
	
var configFilePath = "user://autotranslation.json"
func saveToFile():
	var saveData = saveData()
	var save_game = File.new()
	save_game.open(configFilePath, File.WRITE)
	
	save_game.store_line(JSON.print(saveData, "\t", true))
	
	save_game.close()

func loadFromFile():
	var save_game = File.new()
	if not save_game.file_exists(configFilePath):
		print("AutoTranslation: No saved options found, default values will be used")
		return
	
	save_game.open(configFilePath, File.READ)
	#var saveData = parse_json(save_game.get_as_text())
	var jsonResult = JSON.parse(save_game.get_as_text())
	if(jsonResult.error != OK):
		Log.printerr("AutoTranslation: Error while loading the options file, the file is not a valid json")
		return
	
	var saveData = jsonResult.result
	loadData(saveData)
	save_game.close()

func loadBundledCache():
	var bundledPath:String = "res://Argos/autotranslation.json"
	var bundledFile := File.new()
	if(!bundledFile.file_exists(bundledPath)):
		return
	if(bundledFile.open(bundledPath, File.READ) != OK):
		return
	var jsonResult = JSON.parse(bundledFile.get_as_text())
	bundledFile.close()
	if(jsonResult.error != OK || !(jsonResult.result is Dictionary)):
		return

	var bundledData:Dictionary = jsonResult.result
	var bundledCache:Dictionary = SAVE.loadVar(bundledData, "translationCache", {})
	for cacheKey in bundledCache:
		if(translationCache.has(cacheKey)):
			continue
		# Do not replace a manually edited pending translation.
		var keyString:String = str(cacheKey)
		var separatorPosition:int = keyString.find("\n")
		var originalText:String = keyString.substr(separatorPosition + 1) if separatorPosition >= 0 else keyString
		if(pendingTranslations.has(cacheKey) && str(pendingTranslations[cacheKey]) != originalText):
			continue
		translationCache[cacheKey] = bundledCache[cacheKey]
