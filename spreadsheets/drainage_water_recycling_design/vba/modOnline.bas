Attribute VB_Name = "modOnline"
' Carried over from Bioreactor_Sizing.xlsm (Module2). Changed: ApplyMapLocation and
' SiteLabels set cells instead of form controls, WTmanagement has no stoplog schedule, and
' ExportReportToWord has this workbook's titles and report rows.
'==========================================================================
' ONLINE WEATHER DATA AND MANAGED DRAINAGE (from County_Simulations.xlsm)
'   Observed weather: Daymet single-pixel API (ORNL DAAC), 1980 onward.
'   Site: county centroid from US Census TIGERweb (editable on New Flow File).
' The DRAINMOD .RAI/.TEM files are written with the same rules as County
' Simulations (rain days spread over hours 17-20 in hundredths of an inch,
' temperatures in whole deg F) and kept in <DRAINMOD folder>\online\wx\,
' reused unless "Re-download online data" is Yes on the New Flow File sheet.
'==========================================================================
Public Const DAYMET_URL As String = "https://daymet.ornl.gov/single-pixel/api/data"
Public Const TIGER_COUNTIES As String = "https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/State_County/MapServer"
Public Const TIGER_COUNTIES_2020 As String = "https://tigerweb.geo.census.gov/arcgis/rest/services/Census2020/State_County/MapServer/9"
Private countyCache As Object          ' state FIPS -> Dictionary(normalized county name -> "lat|lon")
Private gUseCurl As Boolean            ' True once curl.exe worked where Windows' HTTP components failed
Private gCountyUrl As String           ' Census county layer that last answered
Private Const HTTP_UA As String = "DRAINMOD-Water-Recycling-Excel/1.0"
Private Const DM_APP As String = "DRAINMOD Bioreactor Sizing"   ' registry key for saved settings
Private Const NET_HINT As String = "Check that the website opens in your web browser. If it does, a VPN, firewall or antivirus program may be blocking secure connections from Excel: try again off the VPN, or ask IT to allow the site."
Public Const SITE_SOIL As String = "SSURGO at the site"   ' Soil box: no soil chosen from the list
Public gLocating As Boolean            ' True while Locate from Map sets the state, county and site

Private Function IsDrainmodFolder(ByVal p As String) As Boolean
    If p = "" Then Exit Function
    If Right$(p, 1) = "\" Then p = Left$(p, Len(p) - 1)
    On Error Resume Next
    IsDrainmodFolder = (Dir$(p & "\inputs", vbDirectory) <> "") And (Dir$(p & "\outputs", vbDirectory) <> "")
End Function

Public Function PickFolder(ByVal title As String, ByVal startAt As String) As String
    With Application.FileDialog(4)                ' msoFileDialogFolderPicker
        .Title = title
        .AllowMultiSelect = False
        If startAt <> "" Then
            If Right$(startAt, 1) <> "\" Then startAt = startAt & "\"
            .InitialFileName = startAt
        End If
        If .Show = -1 Then PickFolder = .SelectedItems(1)
    End With
End Function

'-------------------------------------------------------------- HTTP ----
' Downloads try Windows' HTTP components first (MSXML ServerXMLHTTP and XMLHTTP,
' then WinHttpRequest with TLS 1.3 allowed). If none of them gets an answer from
' the server (for example a secure channel / TLS / SSL handshake error), the
' request is retried with the curl.exe that ships with Windows 10 and 11.
Private Function HttpRequest(ByVal verb As String, ByVal url As String, ByVal body As String, ByVal contentType As String) As String
    Dim tries As Integer, lastErr As String, progId As Variant, answered As Boolean
    Dim stat As Long, txt As String, errMsg As String, errs As String
    For tries = 1 To 3
        answered = False
        stat = 0
        errs = ""
        If Not gUseCurl Then
            For Each progId In Array("MSXML2.ServerXMLHTTP.6.0", "MSXML2.XMLHTTP.6.0", "WinHttp.WinHttpRequest.5.1")
                errMsg = ""
                answered = TryXmlHttp(CStr(progId), verb, url, body, contentType, stat, txt, errMsg)
                If answered Then Exit For
                errs = errs & vbLf & "  " & errMsg
            Next progId
        End If
        If Not answered Then
            errMsg = ""
            answered = TryCurl(verb, url, body, contentType, stat, txt, errMsg)
            If answered Then
                gUseCurl = True          ' use curl for the rest of this session
            Else
                errs = errs & vbLf & "  " & errMsg
                gUseCurl = False
            End If
        End If
        If answered Then
            If stat = 200 Then
                HttpRequest = txt
                Exit Function
            End If
            lastErr = "HTTP " & stat & ": " & Left$(txt, 400)
            If stat = 404 Or stat = 400 Then GoTo GiveUp
        Else
            lastErr = "Could not connect to the server:" & errs & vbLf & vbLf & NET_HINT
        End If
        If stat = 429 Or stat = 503 Then
            Application.Wait Now + TimeSerial(0, 0, 15 * tries)     ' server busy: wait longer
        Else
            Application.Wait Now + TimeSerial(0, 0, 2 * tries)
        End If
    Next tries
GiveUp:
    Err.Raise vbObjectError + 513, "HttpRequest", lastErr & vbLf & "URL: " & url
End Function

' One request through an MSXML / WinHTTP object. Returns True if the server
' answered (any HTTP status), False if no answer came back (error in errMsg).
Private Function TryXmlHttp(ByVal progId As String, ByVal verb As String, ByVal url As String, ByVal body As String, _
        ByVal contentType As String, ByRef stat As Long, ByRef txt As String, ByRef errMsg As String) As Boolean
    Dim http As Object
    On Error GoTo Failed
    Set http = CreateObject(progId)
    If progId <> "MSXML2.XMLHTTP.6.0" Then http.setTimeouts 30000, 30000, 180000, 180000
    If progId = "WinHttp.WinHttpRequest.5.1" Then
        On Error Resume Next
        http.Option(9) = &H2A80          ' TLS 1.0 to 1.3 (TLS 1.3 needs Windows 11)
        If Err.Number <> 0 Then
            Err.Clear
            http.Option(9) = &HA80       ' TLS 1.0 to 1.2
        End If
        On Error GoTo Failed
    End If
    http.Open verb, url, False
    http.setRequestHeader "User-Agent", HTTP_UA
    If contentType <> "" Then http.setRequestHeader "Content-Type", contentType
    If verb = "POST" Then
        http.send body
    Else
        http.send
    End If
    stat = http.Status
    txt = http.responseText
    TryXmlHttp = True
    Exit Function
Failed:
    errMsg = progId & ": " & Trim$(Replace(Replace(Err.Description, vbCr, " "), vbLf, " "))
    TryXmlHttp = False
End Function

' One request through Windows' curl.exe (Windows 10 version 1803 and later).
' --ssl-no-revoke skips only the certificate revocation check, which often
' fails behind firewalls; the certificate itself is still verified.
Private Function TryCurl(ByVal verb As String, ByVal url As String, ByVal body As String, ByVal contentType As String, _
        ByRef stat As Long, ByRef txt As String, ByRef errMsg As String) As Boolean
    Dim exe As String, tmp As String, fOut As String, fHdr As String, fErr As String, fBody As String
    Dim cmd As String, rc As Long, f As Integer, hdr As String, lns() As String, i As Long
    On Error GoTo Failed
    exe = Environ$("SystemRoot") & "\System32\curl.exe"
    If Dir$(exe) = "" Then
        errMsg = "curl.exe: not found (needs Windows 10 version 1803 or later)"
        Exit Function
    End If
    tmp = Environ$("TEMP") & "\drainmod_http_" & Format$(Now, "hhnnss") & Format$((Timer * 1000) Mod 1000, "000")
    fOut = tmp & ".out": fHdr = tmp & ".hdr": fErr = tmp & ".err": fBody = tmp & ".body"
    cmd = """" & exe & """ -sS -L --ssl-no-revoke --connect-timeout 30 --max-time 300" & _
          " -A """ & HTTP_UA & """ -D """ & fHdr & """ -o """ & fOut & """ --stderr """ & fErr & """"
    If verb = "POST" Then
        f = FreeFile
        Open fBody For Binary Access Write As #f
        Put #f, , body
        Close #f
        cmd = cmd & " -X POST --data-binary ""@" & fBody & """"
        If contentType <> "" Then cmd = cmd & " -H ""Content-Type: " & contentType & """"
    End If
    cmd = cmd & " """ & url & """"
    rc = CreateObject("WScript.Shell").Run(cmd, 0, True)
    hdr = ReadTextFile(fHdr, "us-ascii")
    If rc <> 0 Or hdr = "" Then
        errMsg = Trim$(Replace(Replace(ReadTextFile(fErr, "us-ascii"), vbCr, " "), vbLf, " "))
        If errMsg = "" Then errMsg = "exit code " & rc
        errMsg = "curl: " & errMsg
    Else
        lns = Split(Replace(hdr, vbCr, ""), vbLf)
        For i = 0 To UBound(lns)
            If Left$(lns(i), 5) = "HTTP/" Then stat = Val(Split(lns(i), " ")(1))   ' last response wins
        Next i
        txt = ReadTextFile(fOut, "utf-8")
        TryCurl = True
    End If
Cleanup:
    On Error Resume Next
    Kill fOut
    Kill fHdr
    Kill fErr
    Kill fBody
    Exit Function
Failed:
    errMsg = "curl: " & Err.Description
    TryCurl = False
    Resume Cleanup
End Function

Private Function ReadTextFile(ByVal path As String, ByVal charset As String) As String
    Dim st As Object
    On Error GoTo Done
    If Dir$(path) = "" Then Exit Function
    If FileLen(path) = 0 Then Exit Function
    Set st = CreateObject("ADODB.Stream")
    st.Type = 2
    st.charset = charset
    st.Open
    st.LoadFromFile path
    ReadTextFile = st.ReadText
    st.Close
Done:
End Function

Public Function HttpGetText(ByVal url As String) As String
    HttpGetText = HttpRequest("GET", url, "", "")
End Function

Public Function UrlEncode(ByVal s As String) As String
    Dim i As Long, c As String, out As String
    For i = 1 To Len(s)
        c = Mid$(s, i, 1)
        Select Case AscW(c)
            Case 48 To 57, 65 To 90, 97 To 122, 45, 46, 95, 126
                out = out & c
            Case Else
                out = out & "%" & Right$("0" & Hex$(AscW(c) And 255), 2)
        End Select
    Next i
    UrlEncode = out
End Function

'------------------------------------------------------ small helpers ----
' Number to text with a period as the decimal separator, whatever the
' Windows regional settings are.
Public Function NumStr(ByVal x As Double, ByVal decimals As Integer) As String
    Dim fmt As String
    If decimals > 0 Then fmt = "0." & String$(decimals, "0") Else fmt = "0"
    NumStr = Replace(Format$(x, fmt), ",", ".")
    If Left$(NumStr, 1) = "-" And Val(NumStr) = 0 Then NumStr = Mid$(NumStr, 2)
End Function

' Fortran-style Iw
Public Function RJ(ByVal v As Variant, ByVal w As Integer) As String
    RJ = CStr(v)
    If Len(RJ) < w Then RJ = Space$(w - Len(RJ)) & RJ
End Function

' Fortran NINT: round half away from zero
Public Function FNint(ByVal x As Double) As Long
    If x >= 0 Then FNint = Int(x + 0.5) Else FNint = -Int(-x + 0.5)
End Function

Public Function IsLeapYear(ByVal y As Long) As Boolean
    IsLeapYear = ((y Mod 4 = 0) And (y Mod 100 <> 0)) Or (y Mod 400 = 0)
End Function

Public Sub EnsureFolder(ByVal path As String)
    Dim parts() As String, i As Integer, cur As String
    If Right$(path, 1) = "\" Then path = Left$(path, Len(path) - 1)
    parts = Split(path, "\")
    If Left$(path, 2) = "\\" And UBound(parts) >= 3 Then
        cur = "\\" & parts(2) & "\" & parts(3)
        i = 4
    Else
        cur = parts(0)
        i = 1
    End If
    Do While i <= UBound(parts)
        cur = cur & "\" & parts(i)
        If Dir(cur, vbDirectory) = "" Then MkDir cur
        i = i + 1
    Loop
End Sub

Public Function OnlineFolder() As String
    Dim p As String
    p = Sheets("New Flow File").Range("CurrentPath")
    If Right$(p, 1) <> "\" Then p = p & "\"
    OnlineFolder = p & "online\"
    EnsureFolder OnlineFolder
End Function

Public Function SafeName(ByVal s As String) As String
    Dim i As Long, c As String
    For i = 1 To Len(s)
        c = Mid$(s, i, 1)
        If c Like "[A-Za-z0-9_.-]" Then SafeName = SafeName & c Else SafeName = SafeName & "_"
    Next i
    If SafeName = "" Then SafeName = "site"
End Function

Public Function FileHasData(ByVal f As String) As Boolean
    FileHasData = False
    If Trim$(f) = "" Then Exit Function
    If Dir(f) <> "" Then
        If FileLen(f) > 0 Then FileHasData = True
    End If
End Function

Public Function RefreshRequested() As Boolean
    Dim v As String
    On Error Resume Next
    v = LCase$(Trim$(CStr(Sheets("New Flow File").Range("RefreshOnline").Value)))
    On Error GoTo 0
    RefreshRequested = (v = "yes" Or v = "y" Or v = "1" Or v = "true")
End Function

' Site latitude / longitude from the New Flow File sheet (validated)
Public Sub GetSite(ByRef lat As Double, ByRef lon As Double)
    Dim a As Variant, b As Variant
    a = Sheets("New Flow File").Range("SiteLat").Value
    b = Sheets("New Flow File").Range("SiteLon").Value
    If IsEmpty(a) Or IsEmpty(b) Then
        If SetCountyCentroid(False) Then
            a = Sheets("New Flow File").Range("SiteLat").Value
            b = Sheets("New Flow File").Range("SiteLon").Value
        End If
    End If
    If Not IsNumeric(a) Or Not IsNumeric(b) Or IsEmpty(a) Or IsEmpty(b) Then
        Err.Raise vbObjectError + 520, "GetSite", "Enter the site latitude and longitude (decimal degrees) on the New Flow File sheet."
    End If
    lat = CDbl(a): lon = CDbl(b)
    If lon > 0 And lon <= 180 Then
        Err.Raise vbObjectError + 521, "GetSite", "Longitude must be negative (west) for North American sites."
    End If
    If lat < 14 Or lat > 72 Or lon < -180 Or lon > -52 Then
        Err.Raise vbObjectError + 522, "GetSite", "The site (" & lat & ", " & lon & ") is outside North America."
    End If
End Sub

' DRAINMOD station ID: lat and |lon| truncated to 0.1 deg, e.g. 40.24,-88.03 -> 402880
Public Function StationID(ByVal lat As Double, ByVal lon As Double) As String
    Dim a As Long, b As Long
    a = Int(Abs(lat) * 10 + 0.000000001) Mod 1000
    b = Int(Abs(lon) * 10 + 0.000000001) Mod 1000
    StationID = Format$(a, "000") & Format$(b, "000")
End Function

' latitude in DDMM form, as DRAINMOD's climate line expects (e.g. 3959)
Public Function LatDDMM(ByVal lat As Double) As String
    Dim dg As Long, mn As Long
    dg = Int(Abs(lat))
    mn = Int((Abs(lat) - dg) * 60 + 0.000001)
    If mn > 59 Then mn = 59
    LatDDMM = CStr(dg * 100 + mn)
End Function

Private Sub StatusMsg(ByVal s As String)
    Application.StatusBar = s
    DoEvents
End Sub

'---------------------------------------------- DRAINMOD file writers ----
' yr(), jd(): year, day of year; pr(): mm/day; tx(), tn(): deg C; n: days
Public Sub WriteRaiTem(ByVal raiPath As String, ByVal temPath As String, ByVal sid As String, _
        yr() As Long, jd() As Long, pr() As Double, tx() As Double, tn() As Double, ByVal n As Long)
    Dim f As Integer, i As Long, d As Date, m As Integer, dd As Integer
    Dim curKey As Long, key As Long, cnt As Integer, ln As String
    Dim total As Long, baseV As Long, p As Double, h As Integer
    Dim hiF() As Long, loF() As Long, k As Integer, nd As Integer, line2 As String
    Dim curY As Long, curM As Integer

    ' ---- rainfall (.RAI)
    f = FreeFile
    Open raiPath For Output As #f
    curKey = -1: cnt = 0: ln = ""
    For i = 1 To n
        p = Round(pr(i), 2)
        If p > 0 Then
            d = DateSerial(yr(i), 1, 1) + jd(i) - 1
            m = Month(d): dd = Day(d)
            key = yr(i) * 100 + m
            If key <> curKey Then
                If cnt > 0 Then Print #f, ln
                curKey = key: cnt = 0
            End If
            If cnt = 0 Then ln = RJ(sid, 6) & " " & RJ(yr(i), 4) & RJ(m, 2) & " "
            total = FNint(p / 25.4 * 100#)
            baseV = total \ 4
            For h = 17 To 19
                ln = ln & RJ(dd, 2) & RJ(h, 2) & RJ(baseV, 4)
            Next h
            ln = ln & RJ(dd, 2) & "20" & RJ(total - 3 * baseV, 4)
            cnt = cnt + 1
            If cnt = 3 Then
                Print #f, ln
                cnt = 0
            End If
        End If
    Next i
    If cnt > 0 Then Print #f, ln
    Close #f

    ' ---- temperature (.TEM): two lines per month
    f = FreeFile
    Open temPath For Output As #f
    ReDim hiF(1 To 31): ReDim loF(1 To 31)
    nd = 0: curY = -1: curM = -1
    For i = 1 To n
        d = DateSerial(yr(i), 1, 1) + jd(i) - 1
        m = Month(d)
        If yr(i) <> curY Or m <> curM Then
            If nd > 0 Then GoSub FlushTem
            curY = yr(i): curM = m: nd = 0
        End If
        nd = nd + 1
        hiF(nd) = CToF(tx(i)): loF(nd) = CToF(tn(i))
    Next i
    If nd > 0 Then GoSub FlushTem
    Close #f
    Exit Sub

FlushTem:
    ln = RJ(sid, 6) & " " & RJ(curY, 4) & RJ(curM, 2) & "     "
    line2 = ""
    For k = 1 To nd
        If k <= 14 Then
            ln = ln & RJ(hiF(k), 3) & RJ(loF(k), 3)
        Else
            line2 = line2 & RJ(hiF(k), 3) & RJ(loF(k), 3)
        End If
    Next k
    Print #f, ln
    Print #f, line2
    Return
End Sub

' deg C (rounded to 0.1) -> whole deg F with DRAINMOD's single-precision 1.8
Public Function CToF(ByVal c As Double) As Long
    CToF = FNint(CDbl(CSng(Round(c, 1))) * CDbl(CSng(1.8)) + 32#)
End Function

' Thornthwaite heat index from a DRAINMOD .TEM file (long-term monthly means)
Public Function HeatIndexFromTem(ByVal temPath As String) As Long
    Dim f As Integer, ln As String, ln2 As String, m As Integer, s As String
    Dim sumT(1 To 12) As Double, cnt(1 To 12) As Double, k As Long, hi As Double, lo As Double
    Dim idx As Double, tm As Double
    f = FreeFile
    Open temPath For Input As #f
    Do While Not EOF(f)
        Line Input #f, ln
        If Len(ln) >= 13 Then
            m = Val(Mid$(ln, 12, 2))
            ln2 = ""
            If Not EOF(f) Then Line Input #f, ln2
            s = Mid$(ln, 19) & ln2
            If m >= 1 And m <= 12 Then
                For k = 1 To Len(s) - 5 Step 6
                    hi = Val(Mid$(s, k, 3)): lo = Val(Mid$(s, k + 3, 3))
                    sumT(m) = sumT(m) + ((hi + lo) / 2 - 32) / 1.8
                    cnt(m) = cnt(m) + 1
                Next k
            End If
        End If
    Loop
    Close #f
    idx = 0
    For m = 1 To 12
        If cnt(m) > 0 Then
            tm = sumT(m) / cnt(m)
            If tm > 0 Then idx = idx + (tm / 5) ^ 1.514
        End If
    Next m
    HeatIndexFromTem = CLng(idx)
End Function

'------------------------------------------------------------- Daymet ----
Public Sub DaymetDaily(ByVal lat As Double, ByVal lon As Double, ByVal y0 As Long, ByVal y1 As Long, _
        yr() As Long, jd() As Long, pr() As Double, tx() As Double, tn() As Double, ByRef n As Long, ByRef note As String)
    Dim url As String, txt As String, lines() As String, i As Long, hdr As Long
    Dim cols() As String, ci As Integer, cY As Integer, cJ As Integer, cP As Integer, cX As Integer, cN As Integer
    Dim v() As String, nmax As Long, filled As Long, lastY As Long

    url = DAYMET_URL & "?lat=" & NumStr(lat, 6) & "&lon=" & NumStr(lon, 6) & _
          "&vars=prcp,tmax,tmin&start=" & y0 & "-01-01&end=" & y1 & "-12-31&format=csv"
    StatusMsg "Downloading Daymet " & y0 & "-" & y1 & " ..."
    txt = HttpGetText(url)
    txt = Replace(txt, vbCr, "")
    lines = Split(txt, vbLf)
    hdr = -1
    For i = 0 To UBound(lines)
        If LCase$(Left$(Trim$(lines(i)), 5)) = "year," Then hdr = i: Exit For
    Next i
    If hdr < 0 Then Err.Raise vbObjectError + 530, "Daymet", "Unexpected Daymet response:" & vbLf & Left$(txt, 400)
    cols = Split(LCase$(lines(hdr)), ",")
    cY = -1: cJ = -1: cP = -1: cX = -1: cN = -1
    For ci = 0 To UBound(cols)
        Select Case Split(Trim$(cols(ci)), " ")(0)
            Case "year": cY = ci
            Case "yday": cJ = ci
            Case "prcp": cP = ci
            Case "tmax": cX = ci
            Case "tmin": cN = ci
        End Select
    Next ci
    If cY < 0 Or cJ < 0 Or cP < 0 Or cX < 0 Or cN < 0 Then
        Err.Raise vbObjectError + 531, "Daymet", "Daymet response is missing a column: " & lines(hdr)
    End If
    nmax = (y1 - y0 + 1) * 366 + 10
    ReDim yr(1 To nmax): ReDim jd(1 To nmax): ReDim pr(1 To nmax): ReDim tx(1 To nmax): ReDim tn(1 To nmax)
    n = 0: filled = 0
    For i = hdr + 1 To UBound(lines)
        If InStr(lines(i), ",") > 0 Then
            v = Split(lines(i), ",")
            If UBound(v) >= 4 Then
                n = n + 1
                yr(n) = CLng(Val(v(cY))): jd(n) = CLng(Val(v(cJ)))
                pr(n) = Val(v(cP)): tx(n) = Val(v(cX)): tn(n) = Val(v(cN))
                ' Daymet drops Dec 31 in leap years: add it back as day 366
                ' with zero rain and Dec 30 temperatures
                If IsLeapYear(yr(n)) And jd(n) = 365 Then
                    n = n + 1
                    yr(n) = yr(n - 1): jd(n) = 366: pr(n) = 0
                    tx(n) = tx(n - 1): tn(n) = tn(n - 1)
                    filled = filled + 1
                End If
            End If
        End If
    Next i
    If n = 0 Then Err.Raise vbObjectError + 532, "Daymet", "Daymet returned no data for this point and period."
    lastY = yr(n)
    note = "Daymet V4, point " & NumStr(lat, 5) & ", " & NumStr(lon, 5) & "; " & yr(1) & "-" & lastY
    If filled > 0 Then note = note & "; " & filled & " leap-year Dec 31 day(s) filled (0 rain, Dec 30 temperatures)"
    If lastY < y1 Then note = note & "; NOTE: Daymet data end in " & lastY & " (requested " & y1 & ")"
End Sub

'------------------------------------------------ your own weather files ----
' New Flow File!WeatherSource = "My own files" means the run uses .RAI/.TEM
' files the user already has (MyRaiFile / MyTemFile) instead of downloading.
Public Function UseOwnWeatherFiles() As Boolean
    Dim v As String
    On Error Resume Next
    v = LCase$(Trim$(CStr(Sheets("New Flow File").Range("WeatherSource").Value)))
    On Error GoTo 0
    UseOwnWeatherFiles = (Left$(v, 6) = "my own")
End Function

' Confirms (or asks for) the .RAI and .TEM files to use for this run and saves
' the choice in New Flow File!MyRaiFile / MyTemFile. Returns False if cancelled.
Private Function PickOwnWeatherFiles(ByVal periodLabel As String, ByRef rai As String, ByRef tem As String) As Boolean
    Dim ans As VbMsgBoxResult
    rai = Trim$(CStr(Sheets("New Flow File").Range("MyRaiFile").Value))
    tem = Trim$(CStr(Sheets("New Flow File").Range("MyTemFile").Value))
    If FileHasData(rai) And FileHasData(tem) Then
        ans = MsgBox("Use these weather files for the " & periodLabel & " run?" & vbLf & vbLf & _
                     "Rainfall:  " & rai & vbLf & "Temperature:  " & tem & vbLf & vbLf & _
                     "Yes = use them     No = choose other files     Cancel = stop", _
                     vbYesNoCancel + vbQuestion, "Your weather files")
        If ans = vbCancel Then Exit Function
        If ans = vbYes Then
            PickOwnWeatherFiles = True
            Exit Function
        End If
    End If
    rai = PickFile("Select the DRAINMOD rainfall file (.RAI) for " & periodLabel, "DRAINMOD rainfall files", "*.rai", rai)
    If rai = "" Then Exit Function
    If Not FileHasData(tem) And InStrRev(rai, ".") > 0 Then tem = Left$(rai, InStrRev(rai, ".")) & "TEM"   ' suggest the matching name
    tem = PickFile("Select the DRAINMOD temperature file (.TEM) for " & periodLabel, "DRAINMOD temperature files", "*.tem", tem)
    If tem = "" Then Exit Function
    Sheets("New Flow File").Range("MyRaiFile").Value = rai
    Sheets("New Flow File").Range("MyTemFile").Value = tem
    PickOwnWeatherFiles = True
End Function

Public Function PickFile(ByVal title As String, ByVal filterName As String, ByVal pattern As String, ByVal startAt As String) As String
    With Application.FileDialog(3)                ' msoFileDialogFilePicker
        .Title = title
        .AllowMultiSelect = False
        .Filters.Clear
        .Filters.Add filterName, pattern
        .Filters.Add "All files", "*.*"
        If startAt <> "" Then .InitialFileName = startAt
        If .Show = -1 Then PickFile = .SelectedItems(1)
    End With
End Function

'------------------------------------------------- county centroids -----
' County centroid from the US Census TIGERweb counties layer (CENTLAT/
' CENTLON; internal point if no centroid). All counties of a state are read
' in one request and kept for the Excel session.
Private Function StateFips(ByVal st As String) As String
    Select Case st
        Case "Illinois": StateFips = "17"
        Case "Indiana": StateFips = "18"
        Case "Iowa": StateFips = "19"
        Case "Michigan": StateFips = "26"
        Case "Minnesota": StateFips = "27"
        Case "Missouri": StateFips = "29"
        Case "North_Dakota", "North Dakota": StateFips = "38"
        Case "Ohio": StateFips = "39"
        Case "South_Dakota", "South Dakota": StateFips = "46"
        Case "Wisconsin": StateFips = "55"
        Case Else: StateFips = ""
    End Select
End Function

Private Function NormCounty(ByVal s As String) As String
    Dim i As Long, c As String, out As String
    s = LCase$(Replace(s, "_", " "))
    If Right$(s, 7) = " county" Then s = Left$(s, Len(s) - 7)
    If Right$(s, 7) = " parish" Then s = Left$(s, Len(s) - 7)
    If Left$(s, 6) = "saint " Then s = "st " & Mid$(s, 7)
    For i = 1 To Len(s)
        c = Mid$(s, i, 1)
        If c Like "[a-z]" Then out = out & c
    Next i
    NormCounty = out
End Function

' value text after "key": in a JSON object fragment ("" if absent / null)
Private Function JsonFieldText(ByVal obj As String, ByVal key As String) As String
    Dim p As Long, q As Long, c As String
    p = InStr(1, obj, """" & key & """", vbTextCompare)
    If p = 0 Then Exit Function
    p = InStr(p + Len(key) + 2, obj, ":")
    If p = 0 Then Exit Function
    p = p + 1
    Do While Mid$(obj, p, 1) = " "
        p = p + 1
    Loop
    c = Mid$(obj, p, 1)
    If c = """" Then
        q = InStr(p + 1, obj, """")
        JsonFieldText = Mid$(obj, p + 1, q - p - 1)
    Else
        q = p
        Do While q <= Len(obj) And InStr(",}] ", Mid$(obj, q, 1)) = 0
            q = q + 1
        Loop
        JsonFieldText = Mid$(obj, p, q - p)
        If JsonFieldText = "null" Then JsonFieldText = ""
    End If
End Function

Private Function TigerCountyLayerId() As String
    Dim txt As String, p As Long, q As Long, seg As String
    txt = HttpGetText(TIGER_COUNTIES & "?f=json")
    p = InStr(txt, """layers""")
    Do While p > 0
        p = InStr(p + 1, txt, "{")
        If p = 0 Then Exit Do
        q = InStr(p, txt, "}")
        seg = Mid$(txt, p, q - p + 1)
        If JsonFieldText(seg, "name") = "Counties" Then
            TigerCountyLayerId = JsonFieldText(seg, "id")
            Exit Function
        End If
        If InStr(seg, "]") > 0 Then Exit Do
    Loop
    TigerCountyLayerId = ""        ' not found: CountyQuery falls back to known layers
End Function

' Runs a county query (the text after "/query?") on the first Census county
' layer that gives a valid answer: the one that answered last time, the current
' TIGERweb counties layer (found by name), that service's layer 1, and the
' stable Census 2020 counties layer. Census reorganizes TIGERweb from time to
' time, so the layer number cannot be relied on.
Private Function CountyQuery(ByVal params As String) As String
    Dim urls As New Collection, u As Variant, txt As String, lastInfo As String, id As String
    If gCountyUrl <> "" Then urls.Add gCountyUrl
    On Error Resume Next
    id = TigerCountyLayerId()
    If Err.Number <> 0 Then lastInfo = Err.Description
    Err.Clear
    On Error GoTo 0
    If id <> "" Then urls.Add TIGER_COUNTIES & "/" & id
    If id <> "1" Then urls.Add TIGER_COUNTIES & "/1"
    urls.Add TIGER_COUNTIES_2020
    For Each u In urls
        txt = ""
        On Error Resume Next
        txt = HttpGetText(u & "/query?" & params)
        If Err.Number <> 0 Then
            lastInfo = Err.Description
        Else
            lastInfo = Left$(Trim$(Replace(Replace(txt, vbCr, " "), vbLf, " ")), 200)
        End If
        Err.Clear
        On Error GoTo 0
        If InStr(txt, """features""") > 0 And InStr(txt, """error""") = 0 Then
            gCountyUrl = u
            CountyQuery = txt
            Exit Function
        End If
    Next u
    Err.Raise vbObjectError + 590, "County centroid", "the US Census TIGERweb server did not return county data." & _
        vbLf & "Its last answer began: " & lastInfo
End Function

Private Function StateCounties(ByVal fips As String) As Object
    Dim txt As String, url As String, p As Long, q As Long, seg As String, d As Object
    Dim nm As String, la As String, lo As String
    If countyCache Is Nothing Then Set countyCache = CreateObject("Scripting.Dictionary")
    If countyCache.Exists(fips) Then Set StateCounties = countyCache(fips): Exit Function
    url = "where=" & UrlEncode("STATE='" & fips & "'") & _
          "&outFields=" & UrlEncode("NAME,BASENAME,CENTLAT,CENTLON,INTPTLAT,INTPTLON") & "&returnGeometry=false&f=json"
    txt = CountyQuery(url)
    Set d = CreateObject("Scripting.Dictionary")
    p = InStr(txt, """attributes""")
    Do While p > 0
        q = InStr(p, txt, "}")
        seg = Mid$(txt, p, q - p + 1)
        nm = JsonFieldText(seg, "NAME")
        la = JsonFieldText(seg, "CENTLAT"): lo = JsonFieldText(seg, "CENTLON")
        If la = "" Or lo = "" Then la = JsonFieldText(seg, "INTPTLAT"): lo = JsonFieldText(seg, "INTPTLON")
        If nm <> "" And la <> "" And lo <> "" Then d(NormCounty(nm)) = Val(la) & "|" & Val(lo)
        p = InStr(q, txt, """attributes""")
    Loop
    If d.Count = 0 Then Err.Raise vbObjectError + 591, "County centroid", "TIGERweb returned no counties for state " & fips & "."
    countyCache.Add fips, d
    Set StateCounties = d
End Function

' Sets the site latitude/longitude on New Flow File to the centroid of the
' selected county. Returns False (cells unchanged) if it cannot be found.
Public Function SetCountyCentroid(Optional ByVal showErrors As Boolean = False) As Boolean
    Dim st As String, county As String, fips As String, d As Object, k As String, v() As String
    Dim ev As Boolean
    On Error GoTo Failed
    st = Trim$(CStr(Sheets("New Flow File").Range("StateName").Value))
    county = Trim$(CStr(Sheets("DMData").Range("CountyName").Value))
    fips = StateFips(st)
    If fips = "" Or county = "" Then Exit Function
    Application.StatusBar = "Looking up the centroid of " & Replace(county, "_", " ") & " County (US Census TIGERweb) ..."
    DoEvents
    Set d = StateCounties(fips)
    k = NormCounty(county)
    If Not d.Exists(k) Then
        If d.Exists(k & "city") Then k = k & "city" Else Err.Raise vbObjectError + 592, "County centroid", _
            "County '" & county & "' was not found in the Census county list for " & st & "."
    End If
    v = Split(d(k), "|")
    ev = Application.EnableEvents
    Application.EnableEvents = False
    Sheets("New Flow File").Range("SiteLat").Value = Round(Val(v(0)), 4)
    Sheets("New Flow File").Range("SiteLon").Value = Round(Val(v(1)), 4)
    Application.EnableEvents = ev
    Application.StatusBar = False
    SetCountyCentroid = True
    Exit Function
Failed:
    Application.EnableEvents = True
    Application.StatusBar = False
    If showErrors Then MsgBox "Could not look up the county centroid: " & Err.Description & vbLf & vbLf & _
        "Enter the site latitude and longitude on the New Flow File sheet.", vbExclamation
End Function

'------------------------------------------------- main entry: weather ----
' Builds (or reuses) the .RAI/.TEM files for the site and the Daymet years on
' the New Flow File sheet, or uses the user's own files, and stores their paths
' in DMData!RaiPath / TemPath.
Public Function EnsureWeatherFiles() As Boolean
    Dim lat As Double, lon As Double, y0 As Long, y1 As Long
    Dim tag As String, folder As String, sid As String
    Dim rai As String, tem As String, yr() As Long, jd() As Long, pr() As Double, tx() As Double, tn() As Double
    Dim n As Long, note As String, f As Integer

    y0 = Val(Sheets("New Flow File").Range("ObsYear1").Value)
    y1 = Val(Sheets("New Flow File").Range("ObsYear2").Value)
    If y0 < 1980 Then y0 = 1980
    If y1 < y0 Then Err.Raise vbObjectError + 550, "Weather", "Daymet weather: the last year must not be before the first year."

    If UseOwnWeatherFiles() Then
        ' use .RAI/.TEM files the user already has instead of downloading
        If Not PickOwnWeatherFiles("this run", rai, tem) Then
            Err.Raise vbObjectError + 551, "Weather", "No weather files were chosen. Choose your .RAI and .TEM files, " & _
                "or set 'Weather files' on the New Flow File sheet to Download."
        End If
        Sheets("DMData").Range("RaiPath") = rai
        Sheets("DMData").Range("TemPath") = tem
        Sheets("New Flow File").Range("RainfallFileName") = Mid$(rai, InStrRev(rai, "\") + 1) & "  (your file)"
        Sheets("New Flow File").Range("TemperatureFileName") = Mid$(tem, InStrRev(tem, "\") + 1) & "  (your file)"
        StatusMsg "Using your weather files: " & rai & " and " & tem
        EnsureWeatherFiles = True
        Exit Function
    End If

    GetSite lat, lon
    tag = "Daymet_" & y0 & "-" & y1
    sid = StationID(lat, lon)
    folder = OnlineFolder() & "wx\" & SafeName("obs" & y0 & "-" & y1 & "_" & NumStr(lat, 3) & "_" & NumStr(lon, 3)) & "\"
    EnsureFolder folder
    rai = folder & sid & ".RAI"
    tem = folder & sid & ".TEM"

    If RefreshRequested() Or Not FileHasData(rai) Or Not FileHasData(tem) Then
        Application.DisplayStatusBar = True
        MsgBox "The routine is creating the weather file for " & y0 & "-" & y1 & " (Daymet observed weather) at " & _
            NumStr(lat, 3) & ", " & NumStr(lon, 3) & "." & vbLf & vbLf & _
            "This usually takes less than a minute (one download from Daymet). Excel may look unresponsive while " & _
            "it works; progress is shown in the status bar at the bottom of the Excel window." & vbLf & vbLf & _
            "The file is saved, so this period and site will not need to be downloaded again." & vbLf & vbLf & _
            "Click OK to start.", vbInformation, "Creating weather file"
        StatusMsg "Creating weather file for " & y0 & "-" & y1 & " (Daymet) ..."
        DaymetDaily lat, lon, y0, y1, yr, jd, pr, tx, tn, n, note
        StatusMsg "Writing DRAINMOD weather files ..."
        WriteRaiTem rai, tem, sid, yr, jd, pr, tx, tn, n
        f = FreeFile
        Open folder & "README.txt" For Output As #f
        Print #f, "DRAINMOD weather files written by Drainage_Water_Recycling.xlsm"
        Print #f, "Created:      " & Format$(Now, "yyyy-mm-dd hh:nn")
        Print #f, "Station ID:   " & sid
        Print #f, "Site:         lat " & NumStr(lat, 5) & ", lon " & NumStr(lon, 5)
        Print #f, "Source:       " & note
        Print #f, sid & ".RAI   hourly rainfall, hundredths of an inch (rain days spread over hours 17-20)"
        Print #f, sid & ".TEM   daily Tmax/Tmin, deg F"
        Close #f
        StatusMsg "Weather file created for " & y0 & "-" & y1 & " (Daymet). Running DRAINMOD ..."
    End If

    Sheets("DMData").Range("RaiPath") = rai
    Sheets("DMData").Range("TemPath") = tem
    Sheets("New Flow File").Range("RainfallFileName") = sid & ".RAI  (" & tag & ")"
    Sheets("New Flow File").Range("TemperatureFileName") = sid & ".TEM  (" & tag & ")"
    EnsureWeatherFiles = True
End Function

'------------------------------------------------------ DRAINMOD program ----
' Location of the DRAINMOD hydrology program (DMhydro.exe): <DRAINMOD folder>
' \program\dmhydro.exe if it is there, otherwise the file the user picks (the
' choice is remembered for this Windows user). Returns "" if cancelled.
Public Function DMHydroPath(Optional ByVal forceAsk As Boolean = False) As String
    Dim p As String, fd As Object, startAt As String, pick As String, cur As String
    cur = Trim$(CStr(Sheets("New Flow File").Range("CurrentPath").Value))
    If Right$(cur, 1) = "\" Then cur = Left$(cur, Len(cur) - 1)
    On Error Resume Next
    If Not forceAsk And cur <> "" Then
        If Dir$(cur & "\program\dmhydro.exe") <> "" Then
            DMHydroPath = cur & "\program\dmhydro.exe"
            Exit Function
        End If
    End If
    p = GetSetting(DM_APP, "Paths", "DMhydro", "")
    If p <> "" Then
        If Dir$(p) = "" Then p = ""
    End If
    On Error GoTo 0
    If p <> "" And Not forceAsk Then
        DMHydroPath = p
        Exit Function
    End If
    startAt = p
    If startAt = "" Then startAt = cur & "\"
    Set fd = Application.FileDialog(3)            ' msoFileDialogFilePicker
    Do
        With fd
            .Title = "Select the DRAINMOD hydrology program (DMhydro.exe)"
            .AllowMultiSelect = False
            .Filters.Clear
            .Filters.Add "Programs", "*.exe"
            .InitialFileName = startAt
            If .Show <> -1 Then Exit Do               ' cancelled: keep any saved location
            pick = .SelectedItems(1)
        End With
        If LCase$(Mid$(pick, InStrRev(pick, "\") + 1)) = "dmhydro.exe" Then Exit Do
        If MsgBox("The selected file is not named DMhydro.exe:" & vbLf & pick & vbLf & vbLf & _
                  "Use it as the DRAINMOD hydrology program anyway?", vbYesNo + vbQuestion, "DRAINMOD") = vbYes Then Exit Do
        startAt = pick
        pick = ""
    Loop
    If pick <> "" Then
        p = pick
        SaveSetting DM_APP, "Paths", "DMhydro", p
    End If
    DMHydroPath = p
End Function

' True if the DRAINMOD folder (New Flow File!CurrentPath) holds the inputs and
' outputs folders. Otherwise the user picks it. Returns False if cancelled.
Public Function EnsureDrainmodFolder() As Boolean
    Dim p As String, pick As String
    p = Trim$(CStr(Sheets("New Flow File").Range("CurrentPath").Value))
    If IsDrainmodFolder(p) Then
        EnsureDrainmodFolder = True
        Exit Function
    End If
    MsgBox "Select the DRAINMOD folder (it holds the crops, inputs and outputs folders)." & _
           IIf(p <> "", vbLf & vbLf & "The folder now set, " & p & ", does not have them.", ""), vbInformation, "DRAINMOD folder"
    Do
        pick = PickFolder("Select the DRAINMOD folder (contains the crops, inputs and outputs folders)", p)
        If pick = "" Then Exit Function
        If IsDrainmodFolder(pick) Then Exit Do
        MsgBox "The inputs and outputs folders were not found in" & vbLf & pick, vbExclamation, "DRAINMOD folder"
    Loop
    If Right$(pick, 1) = "\" Then pick = Left$(pick, Len(pick) - 1)
    Sheets("New Flow File").Range("CurrentPath").Value = pick
    EnsureDrainmodFolder = True
End Function

'------------------------------------------------ PET correction factors ----
' Monthly PET correction factors for the observed period (1980-2010), the
' "Observed" grid of County_Simulations.xlsm (Temperature Data sheet), read by
' bilinear interpolation at the site. Grid: latitude 36, 39.5, 43, 46.5, 50
' (rows) by longitude -105, -99.25, -92.5, -85.75, -79 (columns); sites
' outside the grid use its nearest edge.
Public Function PetFactorObs(ByVal mon As Integer, ByVal lat As Double, ByVal lon As Double) As Double
    Dim s As String, v() As String, la As Variant, lo As Variant
    Dim r As Integer, c As Integer, f1 As Double, f2 As Double, c1 As Double, c2 As Double, c3 As Double, c4 As Double
    la = Array(36#, 39.5, 43#, 46.5, 50#)
    lo = Array(-105#, -99.25, -92.5, -85.75, -79#)
    Select Case mon
        Case 1: s = "1 0.0603 0.0387 0.0347 0.0585 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1"   ' Jan
        Case 2: s = "0.062 0.2298 0.1061 0.0789 0.123 1 1 0.0199 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1"   ' Feb
        Case 3: s = "0.5906 0.3785 0.2345 0.2019 0.2335 0.1346 0.3131 0.2504 0.1605 0.1145 0.2751 0.1269 0.0643 0.083 0.0261 0.0116 1 1 1 1 1 1 1 1 1"   ' Mar
        Case 4: s = "0.9824 0.7375 0.467 0.458 0.5821 0.4777 0.734 0.4956 0.4174 0.3775 0.706 0.4462 0.4081 0.4288 0.3933 0.8578 0.9243 0.4569 0.4538 0.3507 1.4131 0.6363 0.3679 0.1083 1"   ' Apr
        Case 5: s = "1.2818 0.7518 0.6527 0.5964 0.8314 0.7682 0.765 0.6051 0.5953 0.5084 0.8701 0.6688 0.6246 0.6734 0.6668 0.9778 0.896 0.7516 0.8005 0.68 1.2658 0.8549 0.6399 0.6991 0.6346"   ' May
        Case 6: s = "1.6096 1.1904 1.094 1.0071 1.0583 1.5056 1.2923 0.8868 1.018 0.7192 1.735 0.962 0.7585 1.017 0.9054 1.3248 1.0879 0.7811 0.9558 1.0299 1.2972 1.0362 0.7403 0.9341 0.8935"   ' Jun
        Case 7: s = "1.2079 2.4147 1.6553 1.079 1.0842 1.4798 1.441 1.1069 1.0944 0.6818 2.4809 1.5008 0.8899 1.237 0.9266 2.2853 1.2641 0.9169 1.1026 0.9858 1.3881 1.2841 1.0107 0.8552 0.6831"   ' Jul
        Case 8: s = "1.0137 2.1198 1.6323 1.3252 1.2194 1.0801 1.5284 1.1776 1.2663 0.943 3.813 1.6405 0.8778 1.1173 1.0253 3.4223 1.8068 0.9585 1.1254 0.9695 2.2256 1.4677 1.0346 1.0412 0.8852"   ' Aug
        Case 9: s = "1.4397 1.4877 0.8677 1.0281 0.994 1.8318 1.7373 0.8436 1.2811 0.873 2.2675 1.186 0.9571 0.8235 0.7314 2.1017 1.4933 0.6982 0.744 0.6463 1.6029 1.3018 0.685 0.5954 0.4997"   ' Sep
        Case 10: s = "1.332 0.8569 0.5529 0.6703 0.6093 1.2611 1.041 0.637 0.626 0.5499 1.1162 0.7615 0.6443 0.5223 0.4569 1.0346 0.798 0.4491 0.3993 0.3614 1.1269 0.7672 0.3356 0.2662 0.2664"   ' Oct
        Case 11: s = "0.9029 0.5987 0.2163 0.2289 0.3418 0.2366 0.471 0.2783 0.2076 0.1978 0.2571 0.1807 0.1101 0.1792 0.1863 1 1 1 0.0716 1 1 1 1 1 1"   ' Nov
        Case 12: s = "1 0.0791 0.0551 0.0605 0.1167 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1"   ' Dec
    End Select
    v = Split(s, " ")
    If lat < la(0) Then lat = la(0)
    If lat > la(4) Then lat = la(4)
    If lon < lo(0) Then lon = lo(0)
    If lon > lo(4) Then lon = lo(4)
    r = 0
    Do While r < 3
        If lat < la(r + 1) Then Exit Do
        r = r + 1
    Loop
    c = 0
    Do While c < 3
        If lon < lo(c + 1) Then Exit Do
        c = c + 1
    Loop
    c1 = Val(v(r * 5 + c)): c2 = Val(v(r * 5 + c + 1))
    c3 = Val(v((r + 1) * 5 + c)): c4 = Val(v((r + 1) * 5 + c + 1))
    f1 = (lon - lo(c)) / (lo(c + 1) - lo(c))
    f2 = (lat - la(r)) / (la(r + 1) - la(r))
    PetFactorObs = (c1 + f1 * (c2 - c1)) + f2 * ((c3 + f1 * (c4 - c3)) - (c1 + f1 * (c2 - c1)))
End Function

'-------------------------------------------------- managed drainage ----
' Managed drainage type chosen on New Flow File (WMType):
' DRAINMOD code 2 = controlled drainage (DWM), 3 = subirrigation. Both use the
' weir schedule in the crop files; with subirrigation DRAINMOD pumps water in
' to hold the drains at the weir level.
Public Function WMCode() As Integer
    Dim v As String
    On Error Resume Next
    v = LCase$(Trim$(CStr(Sheets("New Flow File").Range("WMType").Value)))
    On Error GoTo 0
    If Left$(v, 6) = "subirr" Then WMCode = 3 Else WMCode = 2
End Function

Public Sub WTmanagement()
Dim junk$, Crop As String, wtCROP As String, CurPath As String
Dim RaiseMonth As Integer, LowerMonth As Integer, RaiseMonthG As Integer, LowerMonthG As Integer, k As Integer, N As Integer
Dim RaiseWTday As Integer, RaiseDayG As Integer, LowerWTday As Integer, LowerDayG As Integer
Dim WTdepth As Integer, WTDG As Integer, chkFallow As Integer, intCropflag As Integer

RaiseMonth = Sheets("New Flow File").Range("FRaiseMonth")
RaiseMonthG = Sheets("New Flow File").Range("GRaiseMonth")
LowerMonth = Sheets("New Flow File").Range("FLowerMonth")
LowerMonthG = Sheets("New Flow File").Range("GLowerMonth")

RaiseWTday = Sheets("New Flow File").Range("FRaiseDay")
RaiseDayG = Sheets("New Flow File").Range("GRaiseDay")
LowerWTday = Sheets("New Flow File").Range("FLowerDay")
LowerDayG = Sheets("New Flow File").Range("GLowerDay")

WTdepth = Int(Sheets("New Flow File").Range("FRaiseDepth") * 2.54)
WTDG = Int(Sheets("New Flow File").Range("GRaiseDepth") * 2.54)

chkFallow = Sheets("DMData").Range("ChkFallow")
intCropflag = Sheets("New Flow File").Range("intCropflag")

CurPath = Sheets("New Flow File").Range("CurrentPath")

If intCropflag = 2 Then Crop = CurPath & "\crops\soybeans.cin" Else Crop = CurPath & "\crops\corn.cin"

1310 Open Crop For Input As #12
   wtCROP = Mid$(Crop, InStrRev(Crop, "\") + 1)
   wtCROP = Left$(wtCROP, Len(wtCROP) - 4)
   wtCROP = CurPath & "\crops\" & wtCROP & "WT.cin"
   Open wtCROP For Output As #13

'Reads crop file then replaces the water table depth (weir) line
   For N = 1 To 28
       Line Input #12, junk$
       If N = 5 Then
           If RaiseMonth > LowerMonth Then
               For k = 1 To 12
                   If k >= RaiseMonth And k < 12 Then Print #13, Format(RaiseWTday, "@@"); Format(WTdepth, "@@@");
                   If k < LowerMonth Then Print #13, Format(RaiseWTday, "@@"); Format(WTdepth, "@@@");
                   If k = LowerMonth Then Print #13, Format(LowerWTday, "@@"); "200";
                   If k > LowerMonth And k < RaiseMonth Then
                       If chkFallow = 0 Then
                           If k >= RaiseMonthG And k < LowerMonthG Then
                               Print #13, Format(RaiseDayG, "@@"); Format(WTDG, "@@@");
                           Else
                               Print #13, Format(LowerDayG, "@@"); "200";
                           End If
                       Else
                           Print #13, Format(LowerWTday, "@@"); "200";
                       End If
                   End If
                   If k = 12 Then Print #13, Format(RaiseWTday, "@@"); Format(WTdepth, "@@@")
               Next k
           End If
           If LowerMonth > RaiseMonth Then
               For k = 1 To 12
                   If k >= LowerMonth And k < 12 Then
                       If chkFallow = 0 Then
                           If k >= RaiseMonthG And k < LowerMonthG Then
                               Print #13, Format(RaiseDayG, "@@"); Format(WTDG, "@@@");
                           Else
                               Print #13, Format(LowerDayG, "@@"); "200";
                           End If
                       Else
                           Print #13, Format(LowerWTday, "@@"); "200";
                       End If
                   End If
                   If k < RaiseMonth Then Print #13, Format(RaiseWTday, "@@"); "200";
                   If k >= RaiseMonth And k < LowerMonth Then Print #13, Format(RaiseWTday, "@@"); Format(WTdepth, "@@@");
                   If k = 12 Then Print #13, Format(LowerWTday, "@@"); "200"
               Next k
           End If
       Else
           Print #13, junk$
       End If
   Next N
   If intCropflag = 3 And Crop <> CurPath & "\crops\soybeans.cin" Then
       Crop = CurPath & "\crops\soybeans.cin"
       Close #12
       Close #13
       GoTo 1310
   End If
   Close #12
   Close #13

End Sub

'---------------------------------------------- soil helpers (from Module4)
Public Function HttpPostJson(ByVal url As String, ByVal body As String) As String
    HttpPostJson = HttpRequest("POST", url, body, "application/json")
End Function

' Fortran-style fixed field: Fw.d  (right justified, period decimal)
Public Function FmtF(ByVal x As Double, ByVal w As Integer, ByVal d As Integer) As String
    FmtF = NumStr(x, d)
    If Len(FmtF) < w Then FmtF = Space$(w - Len(FmtF)) & FmtF
End Function

' Looks up the SSURGO soil at the site and shows it on the New Flow File sheet
' (soil name and description). Called when the site or root depths change, by
' the soil "Change" button (forceRefresh: query SSURGO again) and before a run.
' Needs the DRAINMOD folder, where the soil files are saved (online\soils).
Public Sub RefreshSoilPreview(Optional ByVal forceRefresh As Boolean = False)
    Dim ev As Boolean
    ev = Application.EnableEvents
    If Not IsDrainmodFolder(Trim$(CStr(Sheets("New Flow File").Range("CurrentPath").Value))) Then
        Sheets("New Flow File").Range("SoilFound").Value = "(looked up from SSURGO when the simulation runs)"
        Exit Sub
    End If
    On Error GoTo Failed
    Application.EnableEvents = False
    Application.Cursor = xlWait
    Sheets("New Flow File").Range("SoilFound").Value = "Looking up the SSURGO soil at the site ..."
    DoEvents
    BuildOnlineSoil forceRefresh
Done:
    Application.Cursor = xlDefault
    Application.EnableEvents = ev
    Application.StatusBar = False
    Exit Sub
Failed:
    Sheets("New Flow File").Range("SoilFound").Value = "Soil lookup failed: " & Err.Description
    Resume Done
End Sub

'------------------------------------------------ soil chosen by name ----
' The soil chosen in the Soil box (New Flow File!SoilChoice), or "" when it
' is "SSURGO at the site" (the dominant soil at the site latitude/longitude).
Public Function SoilChoice() As String
    Dim v As String
    On Error Resume Next
    v = Trim$(CStr(Sheets("New Flow File").Range("SoilChoice").Value))
    On Error GoTo 0
    If v = "" Or LCase$(v) = LCase$(SITE_SOIL) Then SoilChoice = "" Else SoilChoice = v
End Function

' Fills the Soil box dropdown with "SSURGO at the site" and the soils of the
' selected state (first column of <State>Soils on the Soils sheet), listed on
' DMData column P. resetChoice (or a choice not in the new list) sets the box
' back to "SSURGO at the site". Returns the number of soils listed.
Public Function SetSoilChoiceList(Optional ByVal resetChoice As Boolean = False) As Long
    Dim st As String, r As Range, dm As Worksheet, i As Long, n As Long, nm As String, cur As String
    Dim found As Boolean, ev As Boolean, names() As Variant
    Set dm = Sheets("DMData")
    st = Trim$(CStr(Sheets("New Flow File").Range("StateName").Value))
    On Error Resume Next
    Set r = Worksheets("Soils").Range(st & "Soils")
    On Error GoTo 0
    cur = SoilChoice()
    ReDim names(1 To 1, 1 To 1)
    n = 1
    If Not r Is Nothing Then
        ReDim names(1 To r.Rows.Count + 1, 1 To 1)
        For i = 1 To r.Rows.Count
            nm = Trim$(CStr(r.Cells(i, 1).Value))
            If nm <> "" Then
                n = n + 1
                names(n, 1) = nm
                If LCase$(nm) = LCase$(cur) Then found = True
            End If
        Next i
    End If
    names(1, 1) = SITE_SOIL
    dm.Range("P1:P1000").ClearContents
    dm.Range("P1").Resize(n, 1).Value = names
    With Sheets("New Flow File").Range("SoilChoice").Validation
        .Delete
        .Add Type:=xlValidateList, AlertStyle:=xlValidAlertStop, Formula1:="=DMData!$P$1:$P$" & n
        .IgnoreBlank = True
        .InCellDropdown = True
        .InputTitle = "Soil"
        .InputMessage = "Choose a soil from the " & Replace(st, "_", " ") & " soil list, or SSURGO at the site. " & _
                        "Its properties come from SSURGO."
        .ErrorTitle = "Soil"
        .ErrorMessage = "Choose a soil from the list."
    End With
    If resetChoice Or (cur <> "" And Not found) Then
        ev = Application.EnableEvents
        Application.EnableEvents = False
        Sheets("New Flow File").Range("SoilChoice").Value = SITE_SOIL
        Application.EnableEvents = ev
    End If
    SetSoilChoiceList = n - 1
End Function

' value of a workbook name (works whichever sheet is active)
Private Function NV(ByVal nm As String) As Double
    NV = ThisWorkbook.Names(nm).RefersToRange.Cells(1, 1).Value
End Function

'------------------------------------------------------ Report to Word ----
' "Export report to Word" button on the Report sheet: copies the report tables
' (as Word tables), the charts (as pictures) and the references into a new
' Word document and saves it as .docx. Without Word, offers a PDF instead.
Public Sub ExportReportToWord()
    Dim ws As Worksheet, f As Variant, wd As Object, doc As Object, co As ChartObject
    Dim n As Long, sh As Object, wMax As Single, defName As String
    Set ws = Worksheets("Report")
    Application.Calculate
    defName = "Drainage_Water_Recycling_Report_" & Format$(Date, "yyyy-mm-dd") & ".docx"
    If ThisWorkbook.Path <> "" Then defName = ThisWorkbook.Path & "\" & defName
    f = Application.GetSaveAsFilename(defName, "Word document (*.docx), *.docx", , "Export the report to Word")
    If VarType(f) = vbBoolean Then Exit Sub
    On Error Resume Next
    Set wd = CreateObject("Word.Application")
    On Error GoTo Failed
    If wd Is Nothing Then
        If MsgBox("Microsoft Word was not found on this computer. Save the report as a PDF instead?", _
                  vbYesNo + vbQuestion, "Export report") = vbYes Then
            f = Left$(f, InStrRev(f, ".")) & "pdf"
            ws.ExportAsFixedFormat 0, f            ' xlTypePDF
            MsgBox "The report was saved as" & vbLf & f, vbInformation, "Export report"
        End If
        Exit Sub
    End If
    Application.StatusBar = "Exporting the report to Word ..."
    Set doc = wd.Documents.Add
    With doc.PageSetup
        .LeftMargin = 36: .RightMargin = 36: .TopMargin = 50: .BottomMargin = 50
    End With
    wMax = doc.PageSetup.PageWidth - doc.PageSetup.LeftMargin - doc.PageSetup.RightMargin
    doc.Sections(1).Headers(1).Range.Text = "Drainage Water Recycling Design"
    doc.Sections(1).Footers(1).Range.Text = "Drainage Water Recycling Sizing, University of Illinois ABE - " & ThisWorkbook.Name

    ' tables: sections 1 to 7
    PasteReportRange wd, doc, ws.Range("A1:J43"), wMax
    wd.Selection.EndKey 6                          ' wdStory
    wd.Selection.InsertBreak 7                     ' wdPageBreak

    ' charts, as pictures
    wd.Selection.TypeText "Charts"
    wd.Selection.TypeParagraph
    For Each co In ws.ChartObjects
        co.CopyPicture 1, -4147                    ' xlScreen, xlPicture
        DoEvents
        wd.Selection.EndKey 6
        wd.Selection.Paste
        n = doc.InlineShapes.Count
        If n > 0 Then
            Set sh = doc.InlineShapes(n)
            sh.LockAspectRatio = True
            If sh.Width > wMax Then sh.Width = wMax
        End If
        wd.Selection.EndKey 6
        wd.Selection.TypeParagraph
    Next co

    ' references
    PasteReportRange wd, doc, ws.Range("A80:J83"), wMax

    doc.SaveAs2 CStr(f), 16                        ' wdFormatDocumentDefault (.docx)
    Application.CutCopyMode = False
    Application.StatusBar = False
    wd.Visible = True
    wd.Activate
    MsgBox "The report was saved as" & vbLf & f, vbInformation, "Export report"
    Exit Sub
Failed:
    Application.CutCopyMode = False
    Application.StatusBar = False
    MsgBox "The report could not be exported to Word: " & Err.Description, vbExclamation, "Export report"
    If Not wd Is Nothing Then wd.Visible = True
End Sub

Private Sub PasteReportRange(ByVal wd As Object, ByVal doc As Object, ByVal rng As Range, ByVal wMax As Single)
    Dim t As Object
    rng.Copy
    DoEvents
    wd.Selection.EndKey 6                          ' wdStory
    wd.Selection.PasteExcelTable False, False, False
    Application.CutCopyMode = False
    If doc.Tables.Count > 0 Then
        Set t = doc.Tables(doc.Tables.Count)
        t.AutoFitBehavior 2                        ' wdAutoFitWindow
        t.Rows.AllowBreakAcrossPages = False
    End If
    wd.Selection.EndKey 6
    wd.Selection.TypeParagraph
End Sub

'-------------------------------------------------- Locate from Map -----
' Button "Locate from Map" (New Flow File, below Generate Daily Flow Files): opens a map in
' the web browser (as in the County Simulations workbook); the user zooms,
' clicks the field and presses "Use this point", which puts the location on
' the clipboard. The state, county and site latitude/longitude are then set
' from that point, and the soil becomes SSURGO at the site.
Private Sub WriteLocateMap(ByVal path As String, ByVal token As String, ByVal lat0 As Double, ByVal lon0 As Double, ByVal z0 As Integer)
    Dim f As Integer
    f = FreeFile
    Open path For Output As #f
    Print #f, "<!DOCTYPE html>"
    Print #f, "<html><head><meta charset=""utf-8""><title>DRAINMOD - Locate from map</title>"
    Print #f, "<meta name=""viewport"" content=""width=device-width, initial-scale=1"">"
    Print #f, "<link rel=""stylesheet"" href=""https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"">"
    Print #f, "<script src=""https://unpkg.com/leaflet@1.9.4/dist/leaflet.js""></script>"
    Print #f, "<style>"
    Print #f, "html,body{height:100%;margin:0;font-family:Segoe UI,Arial,sans-serif}"
    Print #f, "#map{position:absolute;top:0;bottom:0;left:0;right:0}"
    Print #f, "#panel{position:absolute;top:10px;left:54px;z-index:1000;background:#fff;padding:10px 12px;border-radius:6px;box-shadow:0 1px 6px rgba(0,0,0,.35);max-width:370px;font-size:13px}"
    Print #f, "#panel b{font-size:15px}"
    Print #f, "#coords{font-family:Consolas,monospace;margin:8px 0}"
    Print #f, "button{font-size:13px;padding:5px 10px;cursor:pointer}"
    Print #f, "#use{background:#1F4E79;color:#fff;border:0;border-radius:4px}"
    Print #f, "#use:disabled{background:#9aa5b1;cursor:default}"
    Print #f, "#msg{color:#0a6b0a;margin-top:6px;font-weight:600}"
    Print #f, "#find{width:220px;padding:4px}"
    Print #f, ".note{margin-top:6px;color:#555}"
    Print #f, "</style></head><body>"
    Print #f, "<div id=""map""></div>"
    Print #f, "<div id=""panel""><b>DRAINMOD: locate the site</b>"
    Print #f, "<div class=""note"">Zoom in and click the field. Then click <i>Use this point</i> and return to Excel.</div>"
    Print #f, "<div style=""margin-top:8px""><input id=""find"" placeholder=""Find a place, e.g. Champaign, IL""> <button id=""go"">Find</button></div>"
    Print #f, "<div id=""coords"">No point selected</div>"
    Print #f, "<button id=""use"" disabled>Use this point</button>"
    Print #f, "<div id=""msg""></div>"
    Print #f, "<div class=""note"">Layers (top right): streets or aerial imagery; soil map units (SSURGO) appear when zoomed in.</div></div>"
    Print #f, "<script>"
    Print #f, "var TOKEN='" & token & "', LAT0=" & NumStr(lat0, 5) & ", LON0=" & NumStr(lon0, 5) & ", Z0=" & z0 & ";"
    Print #f, "var map=L.map('map').setView([LAT0,LON0],Z0);"
    Print #f, "var esri='https://server.arcgisonline.com/ArcGIS/rest/services/';"
    Print #f, "var streets=L.tileLayer(esri+'World_Street_Map/MapServer/tile/{z}/{y}/{x}',{maxZoom:19,attribution:'Tiles &copy; Esri, HERE, Garmin, USGS, NGA, EPA, USDA, NPS'}).addTo(map);"
    Print #f, "var imgBase=L.tileLayer(esri+'World_Imagery/MapServer/tile/{z}/{y}/{x}',{maxZoom:19,attribution:'Imagery &copy; Esri, Maxar, Earthstar Geographics'});"
    Print #f, "var imgLabels=L.tileLayer(esri+'Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}',{maxZoom:19});"
    Print #f, "var img=L.layerGroup([imgBase,imgLabels]);"
    Print #f, "var soils=L.tileLayer.wms('https://SDMDataAccess.sc.egov.usda.gov/Spatial/SDM.wms',{layers:'mapunitpoly',format:'image/png',transparent:true,minZoom:12,attribution:'USDA-NRCS SSURGO'}).addTo(map);"
    Print #f, "L.control.layers({'Streets':streets,'Aerial imagery':img},{'Soil map units':soils}).addTo(map);"
    Print #f, "var mk=null,pt=null;"
    Print #f, "map.on('click',function(e){pt=e.latlng;if(mk){mk.setLatLng(pt);}else{mk=L.marker(pt).addTo(map);}"
    Print #f, "document.getElementById('coords').textContent='Latitude '+pt.lat.toFixed(5)+', Longitude '+pt.lng.toFixed(5);"
    Print #f, "document.getElementById('use').disabled=false;document.getElementById('msg').textContent='';});"
    Print #f, "function copyText(t){if(navigator.clipboard&&window.isSecureContext){return navigator.clipboard.writeText(t);}"
    Print #f, "return new Promise(function(res,rej){var a=document.createElement('textarea');a.value=t;document.body.appendChild(a);a.select();"
    Print #f, "try{if(document.execCommand('copy')){res();}else{rej();}}catch(x){rej(x);}document.body.removeChild(a);});}"
    Print #f, "document.getElementById('use').onclick=function(){if(!pt){return;}"
    Print #f, "var t='DRAINMOD_POINT '+TOKEN+' '+pt.lat.toFixed(6)+','+pt.lng.toFixed(6);"
    Print #f, "copyText(t).then(function(){document.getElementById('msg').textContent='Location copied. Return to Excel and click OK.';},"
    Print #f, "function(){document.getElementById('msg').textContent='Could not copy automatically. In Excel click OK, then type: '+pt.lat.toFixed(6)+', '+pt.lng.toFixed(6);});};"
    Print #f, "function findPlace(){var q=document.getElementById('find').value;if(!q){return;}"
    Print #f, "fetch('https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer/findAddressCandidates?f=json&maxLocations=1&countryCode=USA&SingleLine='+encodeURIComponent(q))"
    Print #f, ".then(function(r){return r.json();}).then(function(j){if(j.candidates&&j.candidates.length){var c=j.candidates[0].location;map.setView([c.y,c.x],13);}else{alert('Place not found');}})"
    Print #f, ".catch(function(){alert('Place search is not available');});}"
    Print #f, "document.getElementById('go').onclick=findPlace;"
    Print #f, "document.getElementById('find').onkeydown=function(e){if(e.key==='Enter'){findPlace();}};"
    Print #f, "</script></body></html>"
    Close #f
End Sub

Public Sub LocateFromMap()
    Dim lat0 As Double, lon0 As Double, z0 As Integer, token As String, path As String
    Dim txt As String, lat As Double, lon As Double, ans As VbMsgBoxResult, a As Variant, b As Variant

    On Error GoTo Failed
    a = Sheets("New Flow File").Range("SiteLat").Value
    b = Sheets("New Flow File").Range("SiteLon").Value
    If IsNumeric(a) And IsNumeric(b) And Not IsEmpty(a) And Not IsEmpty(b) Then
        lat0 = a: lon0 = b: z0 = 11
    Else
        lat0 = 42: lon0 = -91: z0 = 5
    End If
    Randomize
    token = CStr(Int(Rnd * 900000) + 100000)
    path = OnlineFolder() & "map\"
    EnsureFolder path
    path = path & "locate.html"
    WriteLocateMap path, token, lat0, lon0, z0
    ThisWorkbook.FollowHyperlink path

    Do
        ans = MsgBox("A map has opened in your web browser." & vbLf & vbLf & _
            "1. Zoom in and click the field (use 'Find a place' or the aerial imagery layer if helpful)." & vbLf & _
            "2. Click 'Use this point' on the map." & vbLf & _
            "3. Come back here and click OK." & vbLf & vbLf & _
            "The state, county and site latitude/longitude will be set from that point, " & _
            "and the soil will be the SSURGO soil at the point.", _
            vbOKCancel + vbInformation, "Locate from Map")
        If ans = vbCancel Then Exit Sub
        txt = ClipboardText()
        If ParseMapPoint(txt, token, lat, lon) Then Exit Do
        txt = InputBox("No location from the map was found on the clipboard." & vbLf & vbLf & _
            "Click 'Use this point' on the map and press OK again, or type the location here as" & vbLf & _
            "latitude, longitude   (for example 40.1123, -88.2410):", "Locate from Map")
        If Trim$(txt) <> "" Then
            If ParseMapPoint("DRAINMOD_POINT " & token & " " & txt, token, lat, lon) Then Exit Do
            MsgBox "Could not read '" & txt & "' as latitude, longitude.", vbExclamation, "Locate from Map"
        End If
    Loop

    ApplyMapLocation lat, lon
    Exit Sub
Failed:
    gLocating = False
    Application.EnableEvents = True
    Application.StatusBar = False
    Application.Cursor = xlDefault
    MsgBox "Locate from Map failed: " & Err.Description, vbExclamation, "Locate from Map"
End Sub

Private Function ClipboardText() As String
    Dim d As Object
    On Error Resume Next
    Set d = GetObject("New:{1C3B4210-F441-11CE-B9EA-00AA006B1A69}")
    d.GetFromClipboard
    ClipboardText = d.GetText
    If ClipboardText = "" Then ClipboardText = CreateObject("htmlfile").parentWindow.clipboardData.GetData("text")
    On Error GoTo 0
End Function

' "DRAINMOD_POINT <token> lat,lon" -> lat, lon (token must match this map)
Private Function ParseMapPoint(ByVal txt As String, ByVal token As String, ByRef lat As Double, ByRef lon As Double) As Boolean
    Dim p As Long, s As String, parts() As String
    p = InStr(txt, "DRAINMOD_POINT " & token & " ")
    If p = 0 Then Exit Function
    s = Trim$(Mid$(txt, p + Len("DRAINMOD_POINT " & token & " ")))
    s = Replace(s, ";", ",")
    If InStr(s, ",") = 0 Then s = Replace(Application.WorksheetFunction.Trim(s), " ", ",")
    parts = Split(s, ",")
    If UBound(parts) < 1 Then Exit Function
    If Not IsNumeric(Val(parts(0))) Or Trim$(parts(0)) = "" Or Trim$(parts(1)) = "" Then Exit Function
    lat = Val(Trim$(parts(0))): lon = Val(Trim$(parts(1)))
    If lon > 0 And lat < 0 Then
        Dim t As Double
        t = lat: lat = lon: lon = t
    End If
    ParseMapPoint = (lat > 14 And lat < 72 And lon > -180 And lon < -52)
End Function

Private Function FipsToState(ByVal fips As String) As String
    Select Case fips
        Case "17": FipsToState = "Illinois"
        Case "18": FipsToState = "Indiana"
        Case "19": FipsToState = "Iowa"
        Case "26": FipsToState = "Michigan"
        Case "27": FipsToState = "Minnesota"
        Case "29": FipsToState = "Missouri"
        Case "38": FipsToState = "North_Dakota"
        Case "39": FipsToState = "Ohio"
        Case "46": FipsToState = "South_Dakota"
        Case "55": FipsToState = "Wisconsin"
        Case Else: FipsToState = "Other"
    End Select
End Function

' Census county containing a point: returns county name, sets state FIPS
Private Function CensusCountyAt(ByVal lat As Double, ByVal lon As Double, ByRef fips As String) As String
    Dim url As String, txt As String, p As Long, q As Long, seg As String
    url = "geometry=" & NumStr(lon, 6) & "," & NumStr(lat, 6) & _
          "&geometryType=esriGeometryPoint&inSR=4326&spatialRel=esriSpatialRelIntersects" & _
          "&outFields=" & UrlEncode("NAME,BASENAME,STATE") & "&returnGeometry=false&f=json"
    txt = CountyQuery(url)
    p = InStr(txt, """attributes""")
    If p = 0 Then Exit Function
    q = InStr(p, txt, "}")
    seg = Mid$(txt, p, q - p + 1)
    fips = JsonFieldText(seg, "STATE")
    CensusCountyAt = JsonFieldText(seg, "NAME")
End Function

Public Function SplitBlanks(ByVal s As String) As String()
    s = Trim$(Replace(s, vbTab, " "))
    Do While InStr(s, "  ") > 0: s = Replace(s, "  ", " "): Loop
    If s = "" Then
        SplitBlanks = Split("")
    Else
        SplitBlanks = Split(s, " ")
    End If
End Function

Public Sub ApplyMapLocation(ByVal lat As Double, ByVal lon As Double)
    Dim ws As Worksheet, fips As String, countyName As String, st As String, r As Range, i As Long
    Dim found As Boolean, report As String

    Set ws = Sheets("New Flow File")
    gLocating = True
    Application.Cursor = xlWait

    ' ---- state and county (US Census)
    Application.StatusBar = "Finding the state and county at " & NumStr(lat, 5) & ", " & NumStr(lon, 5) & " ..."
    DoEvents
    countyName = CensusCountyAt(lat, lon, fips)
    If countyName = "" Then Err.Raise vbObjectError + 600, "Locate from Map", "The point is not inside a US county."
    st = FipsToState(fips)
    Application.EnableEvents = False
    If ws.Range("StateName").Value <> st Then
        ws.Range("StateChoice").Value = Replace(st, "_", " ")
        ws.Calculate
        SetSoilChoiceList True
    End If
    Set r = Worksheets("Counties").Range(st & "Counties")
    For i = 1 To r.Cells.Count
        If NormCounty(CStr(r.Cells(i).Value)) = NormCounty(countyName) Then
            ws.Range("CountyChoice").Value = r.Cells(i).Value
            found = True
            Exit For
        End If
    Next i
    If Not found Then ws.Range("CountyChoice").Value = Replace(countyName, " County", "")
    report = "State: " & Replace(st, "_", " ") & vbLf & "County: " & countyName & IIf(found, "", " (not in this state's county list)")

    ' ---- the point itself; the soil is SSURGO at the point
    ws.Range("SiteLat").Value = Round(lat, 5)
    ws.Range("SiteLon").Value = Round(lon, 5)
    ws.Range("SoilChoice").Value = SITE_SOIL
    SiteLabels "from the map"
    Application.EnableEvents = True
    report = report & vbLf & "Latitude, longitude: " & NumStr(lat, 5) & ", " & NumStr(lon, 5)

    gLocating = False
    Application.StatusBar = "Finding the soil at the point (USDA Soil Data Access) ..."
    DoEvents
    RefreshSoilPreview
    report = report & vbLf & "Soil: " & CStr(ws.Range("SoilFound").Value)

    Application.Cursor = xlDefault
    Application.StatusBar = False
    MsgBox "Location set from the map:" & vbLf & vbLf & report, vbInformation, "Locate from Map"
End Sub

' Where the site latitude/longitude came from
Public Sub SiteLabels(ByVal source As String)
    Dim ev As Boolean
    ev = Application.EnableEvents
    Application.EnableEvents = False
    Sheets("New Flow File").Range("SiteSource").Value = source & " (editable)"
    Application.EnableEvents = ev
End Sub
