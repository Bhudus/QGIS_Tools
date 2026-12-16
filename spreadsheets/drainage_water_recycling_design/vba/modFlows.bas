Attribute VB_Name = "modFlows"
'==========================================================================
' NEW DAILY DRAIN FLOWS FOR DRAINAGE WATER RECYCLING
'   The New Flow File sheet of Bioreactor_Sizing.xlsm, for this workbook: runs
'   DRAINMOD for a site and puts the daily drain flows, rain and reference ET on
'   the Flows sheet.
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
     ' the weather of the run goes beside it, so the two can be read again together
     CopyBeside CStr(Sheets("DMData").Range("RaiPath").Value), CStr(PltFile), "RAI"
     CopyBeside CStr(Sheets("DMData").Range("TemPath").Value), CStr(PltFile), "TEM"
  End If

  stage = "read the daily flows"
  If Not LoadPltFile(CStr(PltFile)) Then Exit Sub
  stage = "read the rain and temperature of the run"
  If Not LoadWeather(CStr(Sheets("DMData").Range("RaiPath").Value), CStr(Sheets("DMData").Range("TemPath").Value)) Then Exit Sub
  If PltFile = outPlt Then
     MsgBox "The daily flows were not saved under a name, but they are on the Flows sheet with the rain and reference ET, read from" & vbLf & _
            outPlt & vbLf & vbLf & "That file is replaced by the next run.", vbInformation, "DRAINMOD"
  Else
     MsgBox "The daily flows were saved as" & vbLf & PltFile & vbLf & vbLf & _
            "and are on the Flows sheet, with the rain and reference ET.", vbInformation, "DRAINMOD"
  End If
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

Private Sub CopyBeside(ByVal src As String, ByVal plt As String, ByVal ext As String)
  Dim dst As String
  dst = Left$(plt, Len(plt) - 3) & ext
  If src = "" Or LCase$(src) = LCase$(dst) Then Exit Sub
  If Not FileExists(src) Then Exit Sub
  DeleteFile dst
  FileCopy src, dst
End Sub

' Button "Read Existing plt & Weather Files" on Main, and "Read a .plt file" on Flows.
' The .RAI and .TEM files of the same run are looked for beside the .plt file.
Public Sub ReadPltFile()
  Dim f As String, startAt As String, rai As String, tem As String
  startAt = CStr(Sheets("DMData").Range("PltPath").Value)
  f = PickFile("Select a DRAINMOD daily output file (.plt)", "DRAINMOD daily output", "*.plt", startAt)
  If f = "" Then Exit Sub
  If Not LoadPltFile(f) Then Exit Sub
  rai = Left$(f, Len(f) - 3) & "RAI"
  tem = Left$(f, Len(f) - 3) & "TEM"
  If Not (FileHasData(rai) And FileHasData(tem)) Then
     MsgBox "The daily flows are on the Flows sheet. Now choose the rainfall (.RAI) and temperature (.TEM) files of the same DRAINMOD run.", vbInformation, "Weather"
     rai = PickFile("Select the rainfall file of the run (.RAI)", "DRAINMOD rainfall files", "*.rai", f)
     If rai <> "" Then tem = PickFile("Select the temperature file of the run (.TEM)", "DRAINMOD temperature files", "*.tem", rai)
     If rai = "" Or tem = "" Then
        MsgBox "No weather was read. The results need the rain and reference ET of the same days: click Read Weather Files on Flows, or paste them there.", vbExclamation, "Weather"
        Exit Sub
     End If
  End If
  If LoadWeather(rai, tem) Then MsgBox "The daily flows in" & vbLf & f & vbLf & "are on the Flows sheet, with the rain and reference ET of the same days.", vbInformation, "DRAINMOD"
End Sub

' Button "Read Weather Files" on Flows
Public Sub ReadWeatherFiles()
  Dim rai As String, tem As String
  rai = PickFile("Select the rainfall file (.RAI)", "DRAINMOD rainfall files", "*.rai", CStr(Sheets("DMData").Range("PltPath").Value))
  If rai = "" Then Exit Sub
  tem = PickFile("Select the temperature file (.TEM)", "DRAINMOD temperature files", "*.tem", rai)
  If tem = "" Then Exit Sub
  If LoadWeather(rai, tem) Then MsgBox "The rain and reference ET are on the Flows sheet.", vbInformation, "Weather"
End Sub

' Puts the rain and reference ET of DRAINMOD weather files on the Flows sheet, for the
' days already there. .RAI: station, year, month, then eight characters an hour (day,
' hour, hundredths of an inch). .TEM: two lines a month of highest and lowest, deg F.
' Reference ET is Hargreaves and Samani (FAO-56, eq. 52) at the latitude of the site.
Public Function LoadWeather(ByVal raiPath As String, ByVal temPath As String) As Boolean
  Dim h As Integer, ln As String, ln2 As String, s As String, y As Long, m As Long, dd As Long, k As Long, i As Long
  Dim w() As Variant, n As Long, d0 As Long, hi As Double, lo As Double, lat As Double, miss As Long, wet As Long, calc As Long
  Dim rainFirst As Long, rainLast As Long, ws As Worksheet
  Set ws = Worksheets("Flows")
  n = ws.Range("NDays").Value
  If n = 0 Then
     MsgBox "Read or paste the daily flows first.", vbExclamation, "Weather"
     Exit Function
  End If
  If n > MAX_DAYS Then n = MAX_DAYS
  d0 = CLng(CDbl(ws.Range("FirstDay").Value))
  lat = Sheets(NFF).Range("SiteLat").Value
  ReDim w(1 To MAX_DAYS, 1 To 2)
  h = FreeFile
  Open raiPath For Input As #h
  Do Until EOF(h)
     Line Input #h, ln
     If Len(ln) >= 22 Then
        y = Val(Mid$(ln, 8, 4)): m = Val(Mid$(ln, 12, 2))
        If y > 1800 And m >= 1 And m <= 12 Then
           i = CLng(CDbl(DateSerial(y, m, 1)))
           If rainFirst = 0 Or i < rainFirst Then rainFirst = i
           If i > rainLast Then rainLast = i
           For k = 15 To Len(ln) - 7 Step 8
              dd = Val(Mid$(ln, k, 2))
              If dd >= 1 And dd <= 31 Then
                 i = CLng(CDbl(DateSerial(y, m, dd))) - d0 + 1
                 If i >= 1 And i <= n Then w(i, 1) = w(i, 1) + Val(Mid$(ln, k + 4, 4)) / 100
              End If
           Next k
        End If
     End If
  Loop
  Close #h
  h = FreeFile
  Open temPath For Input As #h
  Do Until EOF(h)
     Line Input #h, ln
     If Len(ln) >= 24 And Not EOF(h) Then
        Line Input #h, ln2
        y = Val(Mid$(ln, 8, 4)): m = Val(Mid$(ln, 12, 2))
        s = Left$(Mid$(ln, 19) & Space$(84), 84) & ln2
        If y > 1800 And m >= 1 And m <= 12 Then
           For k = 1 To Day(DateSerial(y, m + 1, 0))
              If Trim$(Mid$(s, 6 * k - 5, 6)) <> "" Then
                 hi = Val(Mid$(s, 6 * k - 5, 3)): lo = Val(Mid$(s, 6 * k - 2, 3))
                 i = CLng(CDbl(DateSerial(y, m, k))) - d0 + 1
                 If i >= 1 And i <= n Then w(i, 2) = HargreavesET(lat, i + d0 - 1, hi, lo)
              End If
           Next k
        End If
     End If
  Loop
  Close #h
  For i = 1 To n
     ' a day without rain in a month the file covers is dry; outside the file it is unknown
     If IsEmpty(w(i, 1)) And i + d0 - 1 >= rainFirst And i + d0 - 1 < rainLast + 31 Then w(i, 1) = 0
     If IsEmpty(w(i, 1)) Or IsEmpty(w(i, 2)) Then miss = miss + 1
  Next i
  If miss = n Then
     MsgBox "The weather files do not cover the days of the drain flows (from " & Format$(ws.Range("FirstDay").Value, "m/d/yyyy") & "). Nothing was changed.", vbExclamation, "Weather"
     Exit Function
  End If
  calc = Application.Calculation
  Application.EnableEvents = False
  Application.Calculation = xlCalculationManual
  ws.Range("C" & FIRST_ROW).Resize(MAX_DAYS, 2).Value = w
  ws.Range("D4").Value = "in/day"
  ws.Range("FlowSource").Value = CStr(ws.Range("FlowSource").Value) & "; weather from " & Mid$(raiPath, InStrRev(raiPath, "\") + 1)
  Application.Calculation = calc
  Application.EnableEvents = True
  AutoUpdate
  If miss > 0 Then MsgBox "The weather files have no rain or temperature for " & Format$(miss, "#,##0") & " of the " & Format$(n, "#,##0") & " days of drain flow. Those days count as dry, with no crop use.", vbExclamation, "Weather"
  LoadWeather = True
End Function

' Inches a day, from the day's highest and lowest temperature in deg F
Public Function HargreavesET(ByVal lat As Double, ByVal dayNo As Long, ByVal hiF As Double, ByVal loF As Double) As Double
  Dim pi As Double, j As Double, f As Double, dr As Double, de As Double, x As Double, w As Double, ra As Double, tx As Double, tn As Double, e As Double
  pi = 4 * Atn(1)
  j = dayNo - CLng(CDbl(DateSerial(Year(dayNo), 1, 1))) + 1
  f = lat * pi / 180
  dr = 1 + 0.033 * Cos(2 * pi * j / 365)
  de = 0.409 * Sin(2 * pi * j / 365 - 1.39)
  x = -Tan(f) * Tan(de)
  If x > 0.999999 Then x = 0.999999
  If x < -0.999999 Then x = -0.999999
  w = pi / 2 - Atn(x / Sqr(1 - x * x))
  ra = 1440 / pi * 0.082 * dr * (w * Sin(f) * Sin(de) + Cos(f) * Cos(de) * Sin(w))
  tx = (hiF - 32) / 1.8: tn = (loF - 32) / 1.8
  If tx > tn Then e = 0.0023 * 0.408 * ra * ((tx + tn) / 2 + 17.8) * Sqr(tx - tn) / 25.4
  If e > 0 Then HargreavesET = e
End Function

' Puts the daily drain flows (cm/day) of a .plt file on the Flows sheet, replacing
' those there. DRAINMOD writes one record a day from January 1 of the first year;
' the fifth value is the drain flow. With subirrigation, water pumped in is a
' negative flow: no water reaches the reservoir on those days.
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
  Application.EnableEvents = False
  Application.Calculation = xlCalculationManual
  ws.Range("B" & FIRST_ROW & ":D" & FIRST_ROW + MAX_DAYS - 1).ClearContents
  ws.Range("B" & FIRST_ROW).Resize(n, 1).Value = q
  ws.Range("B3").Value = DateSerial(y, 1, 1)
  ws.Range("D3").Value = "cm/day"
  ws.Range("FlowSource").Value = "DRAINMOD flows from " & f
  Sheets("DMData").Range("PltPath").Value = f
  Application.Calculation = calc
  Application.Calculate
  Application.EnableEvents = True
  If extra Then MsgBox "The file has more than 41 years. The first " & MAX_DAYS & " days were used.", vbInformation, "DRAINMOD"
  LoadPltFile = True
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

Public Sub OpenCode436()
  GoToSheet "Code 436"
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
' Button "Load Site": the values of the chosen site on the Sites sheet (the CSV of the
' Drainage Water Recycling plugin) replace those on Main and Settings.
Public Sub LoadSite()
  Dim s As Worksheet, r As Long, i As Long, c As Long, keys As Variant, cells_ As Variant, site As String
  Dim skipped As String, v As Variant, sh As String
  Set s = Worksheets("Sites")
  site = Trim$(CStr(Sheets("Main").Range("SiteName").Value))
  For i = 6 To 105
     If site <> "" And CStr(s.Cells(i, 1).Value) = site Then r = i: Exit For
  Next i
  If r = 0 Then
     MsgBox "Choose a site in the box above. Its values come from the Sites sheet: click Import Plugin CSV there first.", vbInformation, "Load Site"
     Exit Sub
  End If
  c = SiteColumn("surface_ac")
  If c > 0 Then v = s.Cells(r, c).Value
  If IsEmpty(v) Or Not IsNumeric(v) Then
     MsgBox "The plugin found no place for a reservoir at " & site & ". Nothing was changed.", vbExclamation, "Load Site"
     Exit Sub
  End If
  If MsgBox("Replace the areas, reservoir and soil on Main, and the site values on Settings, with those of " & site & "?", vbYesNo + vbQuestion, "Load Site") <> vbYes Then Exit Sub
  keys = Array("drained_ac", "irrigated_ac", "surface_ac", "depth_ft", "side_slope", "awc_in_in", "ratio", "water_up_ft", "earthwork_cuyd", "storage_acft", "inlet_ft", "lift_ft")
  cells_ = Array("Acres", "IrrigAc", "SurfAc", "WaterD", "SideZ", "AvailW", "LenRatio", "WaterUp", "EarthIn", "EarthRef", "InletFt", "LiftFt")
  Application.EnableEvents = False
  For i = 0 To UBound(keys)
     c = SiteColumn(CStr(keys(i)))
     v = Empty
     If c > 0 Then v = s.Cells(r, c).Value
     If i <= 5 Then sh = "Main" Else sh = "Settings"
     If IsNumeric(v) And Not IsEmpty(v) Then
        Sheets(sh).Range(cells_(i)).Value = v
     Else
        skipped = skipped & vbLf & keys(i)
     End If
  Next i
  c = SiteColumn("liner")
  If c > 0 Then If LCase$(Trim$(CStr(s.Cells(r, c).Value))) = "likely" Then Sheets("Settings").Range("LinerYN").Value = "Yes"
  Application.EnableEvents = True
  AutoUpdate
  If skipped <> "" Then MsgBox "The plugin gave no value for these, so they were not changed:" & skipped, vbInformation, "Load Site"
End Sub

Private Function SiteColumn(ByVal key As String) As Long
  Dim n As Long
  For n = 1 To 40
     If LCase$(Trim$(CStr(Worksheets("Sites").Cells(5, n).Value))) = key Then SiteColumn = n: Exit Function
  Next n
End Function

' Button "Import Plugin CSV" on Sites
Public Sub ImportPluginCsv()
  Dim f As String, n As Long
  f = PickFile("Select the CSV of the Drainage Water Recycling plugin", "CSV files", "*.csv", "")
  If f = "" Then Exit Sub
  n = LoadPluginCsv(f)
  If n > 0 Then MsgBox n & " site(s) are on the Sites sheet. Choose one on Main and click Load Site.", vbInformation, "Import Plugin CSV"
End Sub

' Reads the CSV onto Sites and returns the number of sites, 0 when it is another file
Public Function LoadPluginCsv(ByVal f As String) As Long
  Dim h As Integer, ln As String, s As Worksheet, r As Long, c As Long, i As Long, ch As String, q As Boolean, t As String, all_ As String, lines_ As Variant, k As Long
  h = FreeFile
  Open f For Input As #h
  Do Until EOF(h)
     Line Input #h, ln
     all_ = all_ & ln & vbLf
  Loop
  Close #h
  all_ = Replace(all_, vbCr, "")
  If InStr(1, all_, "site,", vbTextCompare) <> 1 Or InStr(1, all_, "surface_ac", vbTextCompare) = 0 Then
     MsgBox "That file is not the site CSV of the Drainage Water Recycling plugin. Nothing was changed.", vbExclamation, "Import Plugin CSV"
     Exit Function
  End If
  Set s = Worksheets("Sites")
  s.Range("A5:R105").ClearContents
  s.Range("A3").Value = "From " & f
  lines_ = Split(all_, vbLf)
  r = 5
  For k = 0 To UBound(lines_)
     ln = lines_(k)
     If Trim$(ln) <> "" And r <= 105 Then
        c = 1: t = "": q = False
        For i = 1 To Len(ln) + 1
           ch = Mid$(ln, i, 1)
           If ch = """" Then
              If q And Mid$(ln, i + 1, 1) = """" Then
                 t = t & ch: i = i + 1
              Else
                 q = Not q
              End If
           ElseIf (ch = "," And Not q) Or i > Len(ln) Then
              If t <> "" Then
                 If IsNumeric(t) And r > 5 And c > 1 Then s.Cells(r, c).Value = Val(t) Else s.Cells(r, c).Value = t
              End If
              t = "": c = c + 1
           Else
              t = t & ch
           End If
        Next i
        r = r + 1
     End If
  Next k
  LoadPluginCsv = r - 6
End Function

'------------------------------------------------------- best size ----------
Public Sub OpenReservoirSize()
  GoToSheet "Reservoir Size"
End Sub
