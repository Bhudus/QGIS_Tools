Attribute VB_Name = "Sheet9"
Attribute VB_Base = "0{00020820-0000-0000-C000-000000000046}"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = False
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = True
Attribute VB_TemplateDerived = False
Attribute VB_Customizable = True
Attribute VB_Control = "CommandButton3, 36, 3, MSForms, CommandButton"
Attribute VB_Control = "ComboBox1, 20, 4, MSForms, ComboBox"
Attribute VB_Control = "OptionButton11, 19, 5, MSForms, OptionButton"
Attribute VB_Control = "OptionButton10, 17, 6, MSForms, OptionButton"
Attribute VB_Control = "OptionButton9, 14, 7, MSForms, OptionButton"
Attribute VB_Control = "OptionButton8, 12, 8, MSForms, OptionButton"
Attribute VB_Control = "OptionButton7, 10, 9, MSForms, OptionButton"
Attribute VB_Control = "OptionButton6, 8, 10, MSForms, OptionButton"
Attribute VB_Control = "OptionButton5, 7, 11, MSForms, OptionButton"
Attribute VB_Control = "OptionButton4, 6, 12, MSForms, OptionButton"
Attribute VB_Control = "OptionButton3, 4, 13, MSForms, OptionButton"
Attribute VB_Control = "OptionButton2, 3, 14, MSForms, OptionButton"
Attribute VB_Control = "OptionButton1, 1, 15, MSForms, OptionButton"
Attribute VB_Control = "ComboBox2, 21, 16, MSForms, ComboBox"
Attribute VB_Control = "CommandButton1, 22, 17, MSForms, CommandButton"
Attribute VB_Control = "CommandButton2, 24, 18, MSForms, CommandButton"
Attribute VB_Control = "RunDM, 25, 19, MSForms, CommandButton"
Attribute VB_Control = "OptionButton12, 32, 20, MSForms, OptionButton"
Attribute VB_Control = "OptionButton13, 35, 21, MSForms, OptionButton"
Attribute VB_Control = "CheckBox1, 38, 22, MSForms, CheckBox"
#If VBA7 Then
    Private Declare PtrSafe Function ShellExecute Lib "shell32.dll" Alias "ShellExecuteA" _
        (ByVal hwnd As Long, ByVal lpOperation As String, ByVal lpFile As String, ByVal lpParameters As String, ByVal lpDirectory As String, ByVal nShowCmd As Long) As Long
#Else
    Private Declare Function ShellExecute Lib "shell32.dll" Alias "ShellExecuteA" _
        (ByVal hwnd As Long, ByVal lpOperation As String, ByVal lpFile As String, ByVal lpParameters As String, ByVal lpDirectory As String, ByVal nShowCmd As Long) As Long
#End If

Const SW_SHOW = 1
Const SW_SHOWMAXIMIZED = 3

' Managed drainage: shows the weir schedule and the managed drainage type
' (controlled drainage or subirrigation) in columns K:M.
Private Sub CheckBox1_Click()
If CheckBox1.Value = False Then
  Worksheets("New Flow File").Columns("K:M").EntireColumn.Hidden = True
  Worksheets("New Flow File").Range("IntWTMFlag") = 0
Else
  Worksheets("New Flow File").Columns("K:M").EntireColumn.Hidden = False
  Worksheets("New Flow File").Range("IntWTMFlag") = 1
End If
End Sub

' "Change" beside the rainfall file: use your own DRAINMOD .RAI file
Private Sub CommandButton1_Click()
Dim f As String
f = PickFile("Select your DRAINMOD rainfall file (.RAI)", "DRAINMOD rainfall files", "*.rai", CStr(Range("MyRaiFile").Value))
If f = "" Then Exit Sub
Range("MyRaiFile").Value = f
Range("WeatherSource").Value = "My own files"
Range("RainfallFileName").Value = Mid$(f, InStrRev(f, "\") + 1) & "  (your file)"
End Sub

' "Change" beside the temperature file: use your own DRAINMOD .TEM file
Private Sub CommandButton2_Click()
Dim f As String
f = PickFile("Select your DRAINMOD temperature file (.TEM)", "DRAINMOD temperature files", "*.tem", CStr(Range("MyTemFile").Value))
If f = "" Then Exit Sub
Range("MyTemFile").Value = f
Range("WeatherSource").Value = "My own files"
Range("TemperatureFileName").Value = Mid$(f, InStrRev(f, "\") + 1) & "  (your file)"
End Sub

Private Sub ComboBox1_Change()
Dim i As Integer, Counties As String, RCounty As Range
i = ComboBox1.ListIndex + 1
If i < 1 Then Exit Sub
StateName = Worksheets("New Flow File").Range("StateName")
Counties = StateName + "Counties"
Set RCounty = Worksheets("Counties").Range(Counties)
Worksheets("DMData").Range("CountyName") = RCounty(i)
' weather files are downloaded for the site latitude/longitude when the
' simulation runs; the county sets the site (its centroid, editable)
If Not UseOwnWeatherFiles() Then
  Worksheets("New Flow File").Range("RainfallFileName") = "(downloaded when the simulation runs)"
  Worksheets("New Flow File").Range("TemperatureFileName") = "(downloaded when the simulation runs)"
End If
If ActiveSheet.Name = "New Flow File" And Not gLocating Then
  If SetCountyCentroid(True) Then
    SiteLabels "county centroid"
    RefreshSoilPreview
  End If
End If
End Sub

' "Change" beside the soil file: choose any soil of the selected state (Soils
' sheet) in the Soil box, or "SSURGO at the site". The list opens on the Soil
' box; choosing a soil looks up its properties in SSURGO (Worksheet_Change).
Private Sub CommandButton3_Click()
Dim n As Long
' first use for Illinois: the list is replaced by all its hydric soils (SSURGO)
If Range("StateName").Value = "Illinois" And Not HydricListUpdated("Illinois") Then
  MsgBox "The Illinois soil list will now be updated with all the hydric soils in SSURGO " & _
         "(one query to Soil Data Access; it may take up to a minute).", vbInformation, "Hydric soils"
  UpdateIllinoisHydricSoils
End If
n = SetSoilChoiceList(False)
If n = 0 Then
  MsgBox "The Soils sheet has no soil list for " & Replace(Range("StateName").Value, "_", " ") & _
         ". The soil comes from SSURGO at the site.", vbInformation, "Soil"
  Exit Sub
End If
Application.Goto Range("SoilChoice")
Application.StatusBar = "Choose one of the " & n & " soils in the list (or SSURGO at the site)."
On Error Resume Next
Application.SendKeys "%{DOWN}"          ' open the Soil box list
End Sub

' The soil comes from SSURGO (the soil chosen in the Soil box, or the soil at
' the site): look it up again when the soil, the site or the root depths change.
Private Sub Worksheet_Change(ByVal Target As Range)
Dim watch As Range
On Error Resume Next
Set watch = Union(Range("SiteLat"), Range("SiteLon"), Range("MaxRoot"), Range("AvgRoot"), Range("SoilChoice"))
If watch Is Nothing Then Exit Sub
If Intersect(Target, watch) Is Nothing Then Exit Sub
On Error GoTo 0
Application.StatusBar = False
RefreshSoilPreview
End Sub

Private Sub OptionButton12_Click()
If OptionButton12.Value = True Then
   Worksheets("New Flow File").Range("intCropflag") = 3
Else
   Worksheets("New Flow File").Range("intCropflag") = 1
End If

End Sub

Private Sub OptionButton13_Click()
If OptionButton13.Value = True Then
   Worksheets("New Flow File").Range("intCropflag") = 1
Else
   Worksheets("New Flow File").Range("intCropflag") = 3
End If
End Sub

' Generate Daily Drain Flows: Daymet weather and SSURGO soil for the site, drains and
' crop on this sheet, and (with Drainage Water Management ticked) controlled
' drainage or subirrigation; runs DRAINMOD and saves the daily .plt file.
Sub RunDM_Click()
  Dim RetVal As Long, wsh As Object, dmExe As String, CurPath As String, strProjFile As String
  Dim PltFile As Variant, OstFile As String, StartName As String, NewPath As String, outPlt As String, outOst As String
  Dim StrSoil As String, County As String, mgmt As String

  If Not EnsureDrainmodFolder() Then Exit Sub
  dmExe = DMHydroPath()
  If dmExe = "" Then
     MsgBox "DRAINMOD cannot run until you select the DRAINMOD hydrology program (DMhydro.exe).", vbExclamation, "DRAINMOD"
     Exit Sub
  End If
  CurPath = Sheets("New Flow File").Range("CurrentPath")

  ' weather from Daymet (or your own files) and soil from SSURGO at the site,
  ' both saved in the DRAINMOD folder (online) and reused
  On Error GoTo OnlineFailed
  Weather
  Soilss
  On Error GoTo 0
  SetDrainParameters
  If Sheets("New Flow File").Range("IntWTMFlag") = 1 Then WTmanagement
  PROJC
  GENC

  strProjFile = Worksheets("DMData").Range("strProjFile")
  outPlt = CurPath & "\outputs\run0.plt"
  outOst = CurPath & "\outputs\run0.ost"
  DeleteFile outPlt
  DeleteFile outOst
  Application.StatusBar = "Running DRAINMOD ..."
  Set wsh = VBA.CreateObject("WScript.Shell")
  RetVal = wsh.Run("""" & dmExe & """ " & strProjFile, 0, True)
  Application.StatusBar = False
  If Not FileHasData(outPlt) Then
     MsgBox "DRAINMOD did not write the daily output file:" & vbLf & outPlt & vbLf & vbLf & _
            "Check the soil, crop and weather inputs (" & strProjFile & ").", vbExclamation, "DRAINMOD"
     Exit Sub
  End If

  NewPath = CurPath + "\PLT Files"
  EnsureFolder NewPath
  ChDrive Left$(NewPath, 1)
  ChDir NewPath

  StrSoil = Sheets("New Flow File").Range("SoilFileName")
  StateName = Sheets("New Flow File").Range("StateName")
  DrainDepthft = Sheets("New Flow File").Range("DrainDepthft")
  DrainSpaceft = Sheets("New Flow File").Range("DrainSpaceft")
  County = Sheets("DMData").Range("CountyName")
  mgmt = ""
  If Sheets("New Flow File").Range("IntWTMFlag") = 1 Then
     If WMCode() = 3 Then mgmt = "_SubIrr" Else mgmt = "_DWM"
     If UseStoplogWeir() Then mgmt = mgmt & "_Stoplogs"
  End If

  StartName = StateName + "_" + County + "_" + StrSoil + _
   StrMinus1(DrainSpaceft) + StrMinus1(DrainDepthft) + mgmt + ".plt"

  PltFile = Application.GetSaveAsFilename(StartName, fileFilter:="plt File (*.plt), *.plt")
  If VarType(PltFile) = vbBoolean Then
     ' not saved under a name: load DRAINMOD's own output so the Main sheet still uses the new flows
     Application.StatusBar = "Reading the new daily flows into the Main sheet ..."
     Worksheets("Main").LoadPltFile outPlt
     Application.StatusBar = False
     Worksheets("New Flow File").Visible = False
     Worksheets("Main").Activate
     MsgBox "The daily flows were not saved under a name, but they have been read into the Main sheet from" & vbLf & _
            outPlt & vbLf & vbLf & "That file is replaced by the next run.", vbInformation, "DRAINMOD"
     Exit Sub
  End If
  OstFile = Left(PltFile, Len(PltFile) - 4) + ".ost"
  DeleteFile CStr(PltFile): DoEvents
  FileCopy outPlt, PltFile
  If FileExists(outOst) Then
     DeleteFile OstFile: DoEvents
     FileCopy outOst, OstFile
  End If

  ' read the new daily flows into the Main sheet
  Application.StatusBar = "Reading the new daily flows into the Main sheet ..."
  Worksheets("Main").LoadPltFile CStr(PltFile)
  Application.StatusBar = False
  Worksheets("New Flow File").Visible = False
  Worksheets("Main").Activate
  MsgBox "The daily flows were saved as" & vbLf & PltFile & vbLf & vbLf & _
         "and read into the Main sheet.", vbInformation, "DRAINMOD"
  Exit Sub

OnlineFailed:
  Application.StatusBar = False
  MsgBox "Could not prepare the weather or soil inputs:" & vbLf & vbLf & Err.Description & vbLf & vbLf & _
    "Check the site latitude/longitude, the internet connection, and the DRAINMOD folder.", vbExclamation, "DRAINMOD inputs"
End Sub


Function InputState(StateName As String)
Dim Counties As String, RCounty As Range, RSoil As Range
Dim i As Integer


Counties = StateName + "Counties"
Soils = StateName + "Soils"


Set RCounty = Worksheets("Counties").Range(Counties)
ComboBox1.Clear
For i = 1 To RCounty.Count
   ComboBox1.AddItem (RCounty(i))
Next i
Worksheets("New Flow File").Range("StateName") = StateName
SetSoilChoiceList True       ' soil list of the new state; Soil box back to SSURGO at the site
ComboBox1.ListIndex = 0
Worksheets("DMData").Range("CountyName") = RCounty(1)
If Not UseOwnWeatherFiles() Then
  Worksheets("New Flow File").Range("RainfallFileName") = "(downloaded when the simulation runs)"
  Worksheets("New Flow File").Range("TemperatureFileName") = "(downloaded when the simulation runs)"
End If

' soil: SSURGO (looked up when the county centroid is set); the Soil box
' lists the soils of this state (Change beside the soil file)

End Function


Private Sub OptionButton1_Click()
If OptionButton1.Value = True Then
  InputState ("Illinois")
End If
End Sub
Private Sub OptionButton2_Click()
If OptionButton2.Value = True Then
  InputState ("Indiana")
End If
End Sub
Private Sub OptionButton3_Click()
If OptionButton3.Value = True Then
  InputState ("Iowa")
End If
End Sub
Private Sub OptionButton4_Click()
If OptionButton4.Value = True Then
  InputState ("Michigan")
End If
End Sub
Private Sub OptionButton5_Click()
If OptionButton5.Value = True Then
  InputState ("Minnesota")
End If
End Sub
Private Sub OptionButton6_Click()
If OptionButton6.Value = True Then
  InputState ("Missouri")
End If
End Sub
Private Sub OptionButton7_Click()
If OptionButton7.Value = True Then
  InputState ("North_Dakota")
End If
End Sub
Private Sub OptionButton8_Click()
If OptionButton8.Value = True Then
  InputState ("Ohio")
End If
End Sub
Private Sub OptionButton9_Click()
If OptionButton9.Value = True Then
  InputState ("South_Dakota")
End If
End Sub
Private Sub OptionButton10_Click()
If OptionButton10.Value = True Then
  InputState ("Wisconsin")
End If
End Sub
Private Sub OptionButton11_Click()
If OptionButton11.Value = True Then
  InputState ("Other")
End If
End Sub




