Attribute VB_Name = "modFlows"
'==========================================================================
' NEW DAILY DRAIN FLOWS FOR THE SATURATED BUFFER
'   The New Flow File sheet of Bioreactor_Sizing.xlsm, for this workbook: runs
'   DRAINMOD for a site and puts the daily drain flows on the Flows sheet.
'   modDrainmod and modOnline hold the code carried over from that workbook.
'==========================================================================
Private Const NFF As String = "New Flow File"
Private Const FIRST_ROW As Long = 6
Private Const MAX_DAYS As Long = 14975        ' rows with formulas on the Flows sheet

' Button "Generate Daily Drain Flows": Daymet weather and SSURGO soil for the
' site, the drains and crop on the sheet and, with managed drainage, controlled
' drainage or subirrigation; runs DRAINMOD and saves the daily .plt file.
Public Sub GenerateFlows()
  Dim RetVal As Long, wsh As Object, dmExe As String, CurPath As String, strProjFile As String
  Dim PltFile As Variant, OstFile As String, StartName As String, NewPath As String, outPlt As String, outOst As String
  Dim StrSoil As String, County As String, mgmt As String, ny As Long, stage As String

  If Not CheckInputs() Then Exit Sub
  If Not EnsureDrainmodFolder() Then Exit Sub
  dmExe = DMHydroPath()
  If dmExe = "" Then
     MsgBox "DRAINMOD cannot run until you select the DRAINMOD hydrology program (DMhydro.exe).", vbExclamation, "DRAINMOD"
     Exit Sub
  End If
  CurPath = Sheets(NFF).Range("CurrentPath")

  ' weather from Daymet (or your own files) and soil from SSURGO at the site,
  ' both saved in the DRAINMOD folder (online) and reused
  On Error GoTo Failed
  stage = "prepare the weather or soil inputs"
  Weather
  Soilss
  stage = "write the DRAINMOD input files"
  SetDrainParameters
  If Sheets(NFF).Range("IntWTMFlag") = 1 Then WTmanagement
  PROJC
  GENC

  stage = "run DRAINMOD"
  strProjFile = Worksheets("DMData").Range("strProjFile")
  outPlt = CurPath & "\outputs\run0.plt"
  outOst = CurPath & "\outputs\run0.ost"
  DeleteFile outPlt
  DeleteFile outOst
  Application.StatusBar = "Running DRAINMOD ..."
  Set wsh = CreateObject("WScript.Shell")
  RetVal = wsh.Run("""" & dmExe & """ " & strProjFile, 0, True)
  Application.StatusBar = False
  If Not FileHasData(outPlt) Then
     MsgBox "DRAINMOD did not write the daily output file:" & vbLf & outPlt & vbLf & vbLf & _
            "Check the soil, crop and weather inputs (" & strProjFile & ").", vbExclamation, "DRAINMOD"
     Exit Sub
  End If

  stage = "save the daily flows"
  NewPath = CurPath & "\PLT Files"
  EnsureFolder NewPath
  On Error Resume Next                        ' a network folder has no drive letter
  ChDrive Left$(NewPath, 1)
  ChDir NewPath
  On Error GoTo Failed

  StrSoil = Sheets(NFF).Range("SoilFileName")
  County = Sheets("DMData").Range("CountyName")
  mgmt = ""
  If Sheets(NFF).Range("IntWTMFlag") = 1 Then
     If WMCode() = 3 Then mgmt = "_SubIrr" Else mgmt = "_DWM"
  End If
  StartName = Sheets(NFF).Range("StateName") & "_" & County & "_" & StrSoil & _
     StrMinus1(Sheets(NFF).Range("DrainSpaceft").Value) & StrMinus1(Sheets(NFF).Range("DrainDepthft").Value) & mgmt & ".plt"

  PltFile = Application.GetSaveAsFilename(StartName, "plt File (*.plt), *.plt")
  If VarType(PltFile) = vbBoolean Then
     ' not saved under a name: use DRAINMOD's own output
     PltFile = outPlt
  Else
     OstFile = Left$(PltFile, Len(PltFile) - 4) & ".ost"
     DeleteFile CStr(PltFile): DoEvents
     FileCopy outPlt, PltFile
     DeleteFile OstFile: DoEvents             ' never leave an old run's soil temperatures beside new flows
     If FileExists(outOst) Then FileCopy outOst, OstFile
  End If

  stage = "read the daily flows"
  If Not LoadPltFile(CStr(PltFile)) Then Exit Sub
  If PltFile = outPlt Then
     MsgBox "The daily flows were not saved under a name, but they are on the Flows sheet, read from" & vbLf & _
            outPlt & vbLf & vbLf & "That file is replaced by the next run.", vbInformation, "DRAINMOD"
  Else
     MsgBox "The daily flows were saved as" & vbLf & PltFile & vbLf & vbLf & _
            "and are on the Flows sheet.", vbInformation, "DRAINMOD"
  End If
  UseSoilTemperatures CStr(PltFile)
  Worksheets("Main").Activate
  Exit Sub

Failed:
  Application.StatusBar = False
  Application.EnableEvents = True
  Application.Calculation = xlCalculationAutomatic
  Close
  MsgBox "Could not " & stage & ":" & vbLf & vbLf & Err.Description & vbLf & vbLf & _
    "Check the site latitude/longitude, the internet connection, and the DRAINMOD folder.", vbExclamation, "DRAINMOD"
End Sub

' What DRAINMOD and the Flows sheet need, checked before anything is downloaded
Private Function CheckInputs() As Boolean
  Dim ws As Worksheet, msg As String, y0 As Double, y1 As Double
  Set ws = Sheets(NFF)
  If Val(ws.Range("DrainDepthft").Value) <= 0 Or Val(ws.Range("DrainSpaceft").Value) <= 0 Then
     msg = "Enter the drain depth and spacing in feet."
  End If
  If Not UseOwnWeatherFiles() Then
     y0 = Val(ws.Range("ObsYear1").Value): y1 = Val(ws.Range("ObsYear2").Value)
     If y0 < 1980 Then y0 = 1980
     If y1 < y0 Then
        msg = "The last weather year must not be before the first (Daymet starts in 1980)."
     ElseIf y1 - y0 + 1 > 41 Then
        msg = "The Flows sheet holds 41 years. Choose fewer weather years."
     End If
  End If
  If msg <> "" Then MsgBox msg, vbExclamation, "New daily flows"
  CheckInputs = (msg = "")
End Function

' Button "Read existing plt & ost files" on Main, and "Read a .plt file" on Flows
Public Sub ReadPltFile()
  Dim f As String, startAt As String
  startAt = CStr(Sheets("DMData").Range("PltPath").Value)
  f = PickFile("Select a DRAINMOD daily output file (.plt)", "DRAINMOD daily output", "*.plt", startAt)
  If f = "" Then Exit Sub
  If LoadPltFile(f) Then
     MsgBox "The daily flows in" & vbLf & f & vbLf & "are on the Flows sheet.", vbInformation, "DRAINMOD"
     UseSoilTemperatures f
  End If
End Sub

' Puts the daily drain flows (cm/day) of a .plt file on the Flows sheet, replacing
' those there. DRAINMOD writes one record a day from January 1 of the first year;
' the fifth value is the drain flow. With subirrigation, water pumped in is a
' negative flow: no water reaches the buffer on those days.
Public Function LoadPltFile(ByVal f As String) As Boolean
  Dim h As Integer, p(0 To 7) As Double, q() As Variant, n As Long, i As Long, k As Integer, y As Long, ws As Worksheet
  Dim ln As String, v() As String, extra As Boolean, calc As Long
  ReDim q(1 To MAX_DAYS, 1 To 1)
  calc = Application.Calculation
  h = FreeFile
  Open f For Input As #h
  Do Until EOF(h) Or extra
     Line Input #h, ln
     v = SplitBlanks(Replace(ln, ",", " "))
     For i = 0 To UBound(v)                    ' eight values a day, however the lines are broken
        p(k) = Val(v(i))
        k = k + 1
        If k = 8 Then
           k = 0
           If n = MAX_DAYS Then extra = True: Exit For
           n = n + 1
           If n = 1 Then y = Int(p(0))
           If p(4) > 0 Then q(n, 1) = p(4) Else q(n, 1) = 0
        End If
     Next i
  Loop
  Close #h
  If n = 0 Or y < 1800 Or y > 2200 Then
     MsgBox "No daily flows were found in" & vbLf & f & vbLf & vbLf & "The Flows sheet was not changed.", vbExclamation, "DRAINMOD"
     Exit Function
  End If
  Set ws = Worksheets("Flows")
  Application.Calculation = xlCalculationManual
  ws.Range("B" & FIRST_ROW & ":B" & FIRST_ROW + MAX_DAYS - 1).ClearContents
  ws.Range("B" & FIRST_ROW).Resize(n, 1).Value = q
  ws.Range("B3").Value = DateSerial(y, 1, 1)
  ws.Range("D3").Value = "cm/day"
  ws.Range("FlowSource").Value = "DRAINMOD flows from " & f
  Sheets("DMData").Range("PltPath").Value = f
  Application.Calculation = calc
  Application.Calculate
  If extra Then MsgBox "The file has more than 41 years. The first " & MAX_DAYS & " days were used.", vbInformation, "DRAINMOD"
  LoadPltFile = True
End Function

' Offers the mean monthly soil temperatures of DRAINMOD's .ost file, at the middle
' of the saturated soil below the pipe, for the soil temperatures on Settings.
Private Sub UseSoilTemperatures(ByVal pltPath As String)
  Dim ost As String, t(1 To 12) As Double, depthCm As Double, m As Integer, s As String
  If InStrRev(pltPath, ".") = 0 Then Exit Sub
  ost = Left$(pltPath, InStrRev(pltPath, ".")) & "ost"
  If Not FileHasData(ost) Then Exit Sub
  depthCm = 30.48 * (Sheets("Main").Range("WTd").Value + Sheets("Main").Range("Restr").Value) / 2
  If Not MonthlySoilTemp(ost, depthCm, t) Then Exit Sub
  For m = 1 To 12
     s = s & Format$(DateSerial(2001, m, 1), "mmm") & " " & NumStr(t(m), 1) & IIf(m = 6, vbLf, "   ")
  Next m
  If MsgBox("DRAINMOD also simulated the soil temperature. Use its monthly means at " & NumStr(depthCm / 30.48, 1) & _
            " ft, the middle of the saturated soil, for the soil temperatures on Settings (deg C)?" & vbLf & vbLf & s, _
            vbYesNo + vbQuestion, "Soil temperature") = vbYes Then
     For m = 1 To 12
        Sheets("Settings").Range("SoilTemps").Cells(m, 1).Value = Round(t(m), 1)
     Next m
  End If
End Sub

' The .ost has a header line "*<number of depths> <depths in cm>", then a line a
' day: year, day of year, air temperature and the temperature at each depth.
Public Function MonthlySoilTemp(ByVal f As String, ByVal depthCm As Double, ByRef t() As Double) As Boolean
  Dim h As Integer, ln As String, p() As String, nDep As Long, dep() As Double, k As Long, j As Long
  Dim fr As Double, m As Integer, s(1 To 12) As Double, c(1 To 12) As Long
  h = FreeFile
  Open f For Input As #h
  Do Until EOF(h)
     Line Input #h, ln
     p = SplitBlanks(ln)
     If UBound(p) >= 0 Then
        If Left$(p(0), 1) = "*" Then
           If IsNumeric(Mid$(p(0), 2)) And UBound(p) >= 2 Then
              nDep = CLng(Mid$(p(0), 2))
              If nDep > UBound(p) Then nDep = UBound(p)
              ReDim dep(1 To nDep)
              For k = 1 To nDep: dep(k) = Val(p(k)): Next k
              j = 1
              For k = 1 To nDep - 1
                 If dep(k) <= depthCm Then j = k
              Next k
              fr = (depthCm - dep(j)) / (dep(j + 1) - dep(j))
              If fr < 0 Then fr = 0
              If fr > 1 Then fr = 1
           End If
        ElseIf nDep > 1 And UBound(p) >= 2 + nDep Then
           m = Month(DateSerial(CLng(Val(p(0))), 1, 1) + CLng(Val(p(1))) - 1)
           s(m) = s(m) + Val(p(2 + j)) * (1 - fr) + Val(p(3 + j)) * fr
           c(m) = c(m) + 1
        End If
     End If
  Loop
  Close #h
  For m = 1 To 12
     If c(m) = 0 Then Exit Function
     t(m) = s(m) / c(m)
  Next m
  MonthlySoilTemp = True
End Function

'------------------------------------------------------- sheet controls ----
' A new state: its first county, its soil list, and the site of that county
Public Sub StateChanged()
  Dim ev As Boolean
  ev = Application.EnableEvents
  Application.EnableEvents = False
  Sheets(NFF).Calculate
  Sheets(NFF).Range("CountyChoice").Value = Worksheets("Counties").Range(Sheets(NFF).Range("StateName").Value & "Counties").Cells(1, 1).Value
  SetSoilChoiceList True
  Application.EnableEvents = ev
  CountyChanged
End Sub

' A new county sets the site to its centroid (editable) and the soil there
Public Sub CountyChanged()
  If gLocating Then Exit Sub
  If SetCountyCentroid(True) Then
     SiteLabels "county centroid"
     RefreshSoilPreview
  End If
End Sub

Public Sub ShowManagedDrainage()
  Sheets(NFF).Columns("I:O").EntireColumn.Hidden = (Sheets(NFF).Range("IntWTMFlag").Value = 0)
End Sub

Public Sub PickRainfallFile()
  Dim f As String
  f = PickFile("Select your DRAINMOD rainfall file (.RAI)", "DRAINMOD rainfall files", "*.rai", CStr(Sheets(NFF).Range("MyRaiFile").Value))
  If f = "" Then Exit Sub
  Sheets(NFF).Range("MyRaiFile").Value = f
  Sheets(NFF).Range("WeatherSource").Value = "My own files"
  Sheets(NFF).Range("RainfallFileName").Value = Mid$(f, InStrRev(f, "\") + 1) & "  (your file)"
End Sub

Public Sub PickTemperatureFile()
  Dim f As String
  f = PickFile("Select your DRAINMOD temperature file (.TEM)", "DRAINMOD temperature files", "*.tem", CStr(Sheets(NFF).Range("MyTemFile").Value))
  If f = "" Then Exit Sub
  Sheets(NFF).Range("MyTemFile").Value = f
  Sheets(NFF).Range("WeatherSource").Value = "My own files"
  Sheets(NFF).Range("TemperatureFileName").Value = Mid$(f, InStrRev(f, "\") + 1) & "  (your file)"
End Sub

Public Sub PickDrainmodFolder()
  Dim p As String
  p = PickFolder("Select the DRAINMOD folder (contains the crops, inputs and outputs folders)", CStr(Sheets(NFF).Range("CurrentPath").Value))
  If p = "" Then Exit Sub
  If Right$(p, 1) = "\" Then p = Left$(p, Len(p) - 1)
  Sheets(NFF).Range("CurrentPath").Value = p
  EnsureDrainmodFolder
End Sub

' Replaces the Illinois soil list with all its hydric soils in SSURGO
Public Sub UpdateSoilList()
  If Sheets(NFF).Range("StateName").Value <> "Illinois" Then
     MsgBox "Only the Illinois list is updated from SSURGO. The lists of the other states are on the Soils sheet.", vbInformation, "Soils"
  Else
     UpdateIllinoisHydricSoils
  End If
End Sub

'------------------------------------------------------- moving about ------
Public Sub OpenNewFlowFile()
  GoToSheet NFF
End Sub

Public Sub OpenReport()
  Application.Calculate
  GoToSheet "Report"
End Sub

Public Sub OpenCode604()
  GoToSheet "Code 604"
End Sub

Public Sub OpenSettings()
  GoToSheet "Settings"
End Sub

Public Sub ReturnToMain()
  GoToSheet "Main"
End Sub

Public Sub GoToSheet(ByVal nm As String)
  Worksheets(nm).Visible = xlSheetVisible
  Worksheets(nm).Activate
  On Error Resume Next
  ActiveWindow.ScrollRow = 1
  ActiveWindow.ScrollColumn = 1
End Sub

'------------------------------------------------------- pictures of buttons
' A click on a state, a crop or the drainage water management box. The button's
' name ends in the choice: "state_North Dakota", "crop_Continuous Corn".
Public Sub PickState()
  ChooseState Mid$(CStr(Application.Caller), 7)
End Sub

Public Sub ChooseState(ByVal st As String)
  If Sheets(NFF).Range("StateChoice").Value <> st Then Sheets(NFF).Range("StateChoice").Value = st
End Sub

Public Sub PickCrop()
  Sheets(NFF).Range("CropChoice").Value = Mid$(CStr(Application.Caller), 6)
End Sub

Public Sub ToggleManaged()
  Dim r As Range
  Set r = Sheets(NFF).Range("ManagedChoice")
  If r.Value = "Yes" Then r.Value = "No" Else r.Value = "Yes"
End Sub

'------------------------------------------------------- QGIS plugin site ---
' Button "Load Site": the values of the chosen site on the Sites sheet (the CSV
' of the Saturated Buffers plugin) replace those on Main and Settings.
Public Sub LoadSite()
  Dim s As Worksheet, r As Long, i As Long, c As Long, keys As Variant, cells_ As Variant, site As String
  Dim n As Long, skipped As String, v As Variant
  Set s = Worksheets("Sites")
  site = Trim$(CStr(Sheets("Main").Range("SiteName").Value))
  For i = 6 To 105
     If site <> "" And CStr(s.Cells(i, 1).Value) = site Then r = i: Exit For
  Next i
  If r = 0 Then
     MsgBox "Choose a site in the box above. Its values come from the Sites sheet, where the CSV of the Saturated Buffers QGIS plugin is pasted.", vbInformation, "Load Site"
     Exit Sub
  End If
  If MsgBox("Replace the values on Main, and the buffer site values on Settings, with those of " & site & "?", vbYesNo + vbQuestion, "Load Site") <> vbYes Then Exit Sub
  keys = Array("drained_ac", "coef_in_day", "length_ft", "width_ft", "k_ft_day", "restr_ft", "wt_ft", "drop_ft", "porosity", "lambda_day", "no3_mg_l", "max_bank_ft", "om_pct", "structures")
  cells_ = Array("Acres", "Coef", "bufL", "bufW", "bufK", "Restr", "WTd", "Drop", "Por", "Lam", "NitrateN", "Bank", "OMp", "Nstr")
  For i = 0 To UBound(keys)
     c = 0
     For n = 1 To 40
        If LCase$(Trim$(CStr(s.Cells(5, n).Value))) = keys(i) Then c = n: Exit For
     Next n
     v = Empty
     If c > 0 Then v = s.Cells(r, c).Value
     If IsNumeric(v) And Not IsEmpty(v) Then
        If i <= 10 Then
           Sheets("Main").Range(cells_(i)).Value = v
        Else
           Sheets("Settings").Range(cells_(i)).Value = v
        End If
     Else
        skipped = skipped & vbLf & keys(i)
     End If
  Next i
  If skipped <> "" Then MsgBox "The plugin gave no value for these, so they were not changed:" & skipped, vbInformation, "Load Site"
End Sub
