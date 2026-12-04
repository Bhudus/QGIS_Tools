Attribute VB_Name = "Sheet9"
Attribute VB_Base = "0{00020820-0000-0000-C000-000000000046}"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = False
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = True
Attribute VB_TemplateDerived = False
Attribute VB_Customizable = True

' Controls on this sheet are Form Controls (not ActiveX), so they work when
' Office has ActiveX disabled. EnsureControls (run from Workbook_Open) creates
' any that are missing; Workbook_Open also assigns each control's macro.
' The soil picker is an in-cell drop-down on the Soil Name cell. B11 (named
' SoilSource) is an in-cell drop-down for where the soil properties come from:
' "Representative Soil" (the Illinois soils table) or "SSURGO Soil Properties"
' (USDA-NRCS Soil Data Access; see the SSURGO section at the end).

' Time the splash screen is scheduled to close (so it can be cancelled on close)
Private SplashCloseAt As Date

' Choices of the property source drop-down (B11)
Private Const SRC_REP As String = "Representative Soil"
Private Const SRC_SSURGO As String = "SSURGO Soil Properties"
Private Const SDA_URL As String = "https://sdmdataaccess.sc.egov.usda.gov/tabular/post.rest"

Private Function SpacingSheet() As Worksheet
    Set SpacingSheet = ThisWorkbook.Worksheets("Spacing")
End Function

Private Function ShapeExists(ws As Worksheet, ByVal nm As String) As Boolean
    Dim shp As Shape
    On Error Resume Next
    Set shp = ws.Shapes(nm)
    ShapeExists = Not shp Is Nothing
    On Error GoTo 0
End Function

Private Sub ShowShape(ws As Worksheet, ByVal nm As String, ByVal bShow As Boolean)
    If ShapeExists(ws, nm) Then
        If bShow Then ws.Shapes(nm).Visible = msoTrue Else ws.Shapes(nm).Visible = msoFalse
    End If
End Sub

' Creates the sheet's Form Controls if they are missing (positions match the original layout, in points)
Public Sub EnsureControls()
    Dim ws As Worksheet, shp As Shape
    Set ws = SpacingSheet

    ' The soil picker is an in-cell drop-down on the Soil Name cell (see EnsureSoilDropdown)
    If ShapeExists(ws, "ComboBox2") Then ws.Shapes("ComboBox2").Delete
    AddButton ws, "CommandButton2", "Navigate to Official Soil Series Description", 225, 21.75, 121.5, 74.25
    AddButton ws, "CommandButton1", "Calculate Drain Spacing", 225.75, 100.5, 120, 45.75
    AddButton ws, "CommandButton4", "View General Recommendations", 225, 150.75, 119.25, 45
    Dim dgVisible As Boolean
    If ShapeExists(ws, "Drainage Groups") Then dgVisible = (ws.Shapes("Drainage Groups").Visible = msoTrue)
    AddCheckBox ws, "CheckBox1", "View Drainage Groups", 225, 200.25, 119.25, 48, dgVisible
    AddCheckBox ws, "CheckBox4", "Adjust Profile Depth", 224.25, 254.25, 121.5, 39, _
        (ws.Range("ChkSoilDepth").Value = 1)

    If Not ShapeExists(ws, "ProfileDepthCover") Then
        Set shp = ws.Shapes.AddShape(msoShapeRectangle, 15.75, 324.75, 333, 21.75)
        shp.Name = "ProfileDepthCover"
        shp.Fill.ForeColor.RGB = RGB(&H83, &HCC, &HEB)
        shp.Line.Visible = msoFalse
        shp.Visible = IIf(ws.Range("ChkSoilDepth").Value = 1, msoFalse, msoTrue)
    End If
End Sub

Private Sub AddButton(ws As Worksheet, ByVal nm As String, ByVal cap As String, _
                      ByVal L As Single, ByVal t As Single, ByVal w As Single, ByVal h As Single)
    Dim shp As Shape
    If ShapeExists(ws, nm) Then Exit Sub
    Set shp = ws.Shapes.AddFormControl(xlButtonControl, L, t, w, h)
    shp.Name = nm
    shp.OLEFormat.Object.Caption = cap
End Sub

Private Sub AddCheckBox(ws As Worksheet, ByVal nm As String, ByVal cap As String, _
                        ByVal L As Single, ByVal t As Single, ByVal w As Single, ByVal h As Single, _
                        ByVal checked As Boolean)
    Dim shp As Shape
    If ShapeExists(ws, nm) Then Exit Sub
    Set shp = ws.Shapes.AddFormControl(xlCheckBox, L, t, w, h)
    shp.Name = nm
    shp.OLEFormat.Object.Caption = cap
    If checked Then shp.ControlFormat.Value = xlOn Else shp.ControlFormat.Value = xlOff
End Sub

' Splash screen: the hidden picture SplashScreen on this sheet is shown centred
' in the window when the workbook opens, and closes after 5 seconds or when clicked.
Public Sub ShowSplash()
    Dim ws As Worksheet, shp As Shape, vr As Range, w As Single
    Set ws = SpacingSheet
    If Not ShapeExists(ws, "SplashScreen") Then Exit Sub
    Set shp = ws.Shapes("SplashScreen")
    ws.Activate
    Set vr = ThisWorkbook.Windows(1).VisibleRange
    shp.LockAspectRatio = msoTrue
    w = vr.Width * 0.9
    If w > 720 Then w = 720
    shp.Width = w
    shp.Left = vr.Left + (vr.Width - shp.Width) / 2
    shp.Top = vr.Top + (vr.Height - shp.Height) / 2
    If shp.Top < vr.Top Then shp.Top = vr.Top
    shp.ZOrder msoBringToFront
    shp.OnAction = "Sheet9.HideSplash"
    shp.Visible = msoTrue
    SplashCloseAt = Now + TimeSerial(0, 0, 5)
    Application.OnTime SplashCloseAt, "Sheet9.HideSplash"
End Sub

Public Sub HideSplash()
    On Error Resume Next
    If SplashCloseAt <> 0 Then Application.OnTime SplashCloseAt, "Sheet9.HideSplash", , False
    SplashCloseAt = 0
    ThisWorkbook.Worksheets("Spacing").Shapes("SplashScreen").Visible = msoFalse
End Sub

' "View Drainage Groups" check box
Public Sub CheckBox1_Click()
    Dim ws As Worksheet
    Set ws = SpacingSheet
    ShowShape ws, "Drainage Groups", (ws.Shapes("CheckBox1").ControlFormat.Value = xlOn)
End Sub

' "Adjust Profile Depth" check box
Public Sub CheckBox4_Click()
    Dim ws As Worksheet
    Set ws = SpacingSheet
    If ws.Shapes("CheckBox4").ControlFormat.Value <> xlOn Then
        ws.Range("ChkSoilDepth") = 0
        ShowShape ws, "ProfileDepthCover", True
    Else
        ws.Range("ChkSoilDepth") = 1
        ws.Range("SSDepth") = ws.Range("MSDepth")
        ShowShape ws, "ProfileDepthCover", False
        ws.Range("SSDepth").Select
    End If
End Sub

' Soil name drop-down: a Data Validation list on the Soil Name cell (B3).
' Its look is the cell's formatting, so change font/fill with normal cell formatting.
' Formatting is applied only the first time the list is set up.
Public Sub EnsureSoilDropdown()
    Dim ws As Worksheet, src As String, hasList As Boolean, t As Long
    Set ws = SpacingSheet
    src = "=Soils!" & ThisWorkbook.Worksheets("Soils").Range("Soils").Columns(1).Address
    t = -1
    On Error Resume Next
    t = ws.Range("SoilName").Validation.Type
    On Error GoTo 0
    hasList = (t = xlValidateList)

    With ws.Range("SoilName").MergeArea
        .Validation.Delete
        .Validation.Add Type:=xlValidateList, AlertStyle:=xlValidAlertStop, Formula1:=src
        .Validation.InCellDropdown = True
        .Validation.ErrorTitle = "Soil Name"
        .Validation.ErrorMessage = "Pick a soil from the list."
        If Not hasList Then
            .Interior.Color = RGB(0, 192, 192)
            .Font.Name = "Calibri"
            .Font.Size = 16
            .Font.Bold = True
            .Font.Color = RGB(0, 0, 255)
            .HorizontalAlignment = xlCenter
            .VerticalAlignment = xlCenter
        End If
    End With
    EnsureSourceDropdown
    EnsureSubDropdown
End Sub

' Property source drop-down on B11 (named SoilSource)
Public Sub EnsureSourceDropdown()
    Dim ws As Worksheet, v As String
    Set ws = SpacingSheet
    v = CStr(ws.Range("SoilSource").Value)
    With ws.Range("SoilSource").MergeArea
        .Validation.Delete
        .Validation.Add Type:=xlValidateList, AlertStyle:=xlValidAlertStop, _
            Formula1:=SRC_REP & "," & SRC_SSURGO
        .Validation.InCellDropdown = True
        .Validation.ErrorTitle = "Soil properties"
        .Validation.ErrorMessage = "Pick " & SRC_REP & " or " & SRC_SSURGO & "."
    End With
    If v <> SRC_REP And v <> SRC_SSURGO Then
        Application.EnableEvents = False
        ws.Range("SoilSource").Value = SRC_REP
        Application.EnableEvents = True
    End If
End Sub

Private Function UseSsurgo() As Boolean
    UseSsurgo = (CStr(SpacingSheet.Range("SoilSource").Value) = SRC_SSURGO)
End Function

' Called from Worksheet_Change when the Soil Name cell changes
Private Sub SoilNameChanged()
    Dim ws As Worksheet, i As Variant
    Set ws = SpacingSheet
    i = Application.Match(ws.Range("SoilName").Value, _
            ThisWorkbook.Worksheets("Soils").Range("Soils").Columns(1), 0)
    If IsError(i) Then
        ' Cleared or not a listed soil: put the current soil back
        i = Application.Match(ws.Range("SoilNumber").Value, _
                ThisWorkbook.Worksheets("Soils").Range("Soils").Columns(2), 0)
        If IsError(i) Then i = SoilIndex("Drummer")
    End If
    LoadSoil CLng(i)
End Sub

' Row of a soil in the Soils table (by name), or of the first soil if not found
Public Function SoilIndex(ByVal soil As String) As Long
    Dim i As Variant
    i = Application.Match(soil, ThisWorkbook.Worksheets("Soils").Range("Soils").Columns(1), 0)
    If IsError(i) Then SoilIndex = 1 Else SoilIndex = CLng(i)
End Function

Private Sub Worksheet_Change(ByVal Target As Range)
    If Not Intersect(Target, Me.Range("SoilName").MergeArea) Is Nothing Then
        SoilNameChanged
    ElseIf Not Intersect(Target, Me.Range("SoilSource").MergeArea) Is Nothing Then
        SoilNameChanged            ' reload the current soil from the chosen source
    End If
End Sub

' Copies soil i (row in the Soils table) to the Spacing sheet and shows its drainage-group picture
Public Sub LoadSoil(ByVal i As Long)
    Dim ws As Worksheet, RSoil As Range
    Set ws = SpacingSheet
    Set RSoil = ThisWorkbook.Worksheets("Soils").Range("Soils")
    Application.EnableEvents = False
    On Error GoTo Done
    ShowShape ws, CStr(ws.Range("DrainageGroup").Value), False
    ws.Range("SoilFileName") = RSoil(i, 7)
    ws.Range("SoilName") = RSoil(i, 1)
    ws.Range("SoilNumber") = RSoil(i, 2)
    ws.Range("DrainageGroup") = RSoil(i, 3)
    ws.Range("Conductivity") = RSoil(i, 4)
    ws.Range("DPorosity") = RSoil(i, 5)
    ws.Range("MSDepth") = RSoil(i, 6)
    ws.Range("SSDepth") = RSoil(i, 6)
    ws.Range("OSSD") = RSoil(i, 8)
    ShowShape ws, CStr(ws.Range("DrainageGroup").Value), True
    ws.Range("SoilFileName").ClearComments
    If UseSsurgo() Then ApplySsurgo CStr(RSoil(i, 1))
Done:
    Application.EnableEvents = True
    If Err.Number <> 0 Then MsgBox "Could not load soil: " & Err.Description
End Sub

' "Calculate Drain Spacing" button
Public Sub CommandButton1_Click()
    Dim ws As Worksheet
    Set ws = SpacingSheet
    With formSpacing
        .Width = 313
        .Height = 431
        .cmdShow.Caption = "Show Diagram"
        .txtImpDepth.Text = ws.Range("SSDepth")
        .txtTImpDepth.Text = ws.Range("SSDepth")
        .txtSImpDepth.Text = ws.Range("SSDepth")

        .txtTDrainPor.Text = ws.Range("DPorosity")

        .txtHydCon.Text = ws.Range("Conductivity")
        .txtTHydCon.Text = ws.Range("Conductivity")
        .txtSHydCon.Text = ws.Range("Conductivity")

        .tabSpacing.Value = 0
        .frapicSteady.Visible = False
        .frapicKirkham.Visible = False
        .frapicTransient.Visible = True
        .frapicSubirrigate.Visible = False

        .Show
    End With
End Sub

' "Navigate to Official Soil Series Description" button
Public Sub CommandButton2_Click()
    Dim url As String
    url = SpacingSheet.Range("OSSD")
    ThisWorkbook.FollowHyperlink url
End Sub

' "View General Recommendations" button
Public Sub CommandButton4_Click()
    With PictureForm
        .picSteady.Visible = False
        .picTransient.Visible = False
        .picSubIrrigate.Visible = False
        .picSpacing.Visible = True
        .Show
    End With
End Sub

'================================================================ SSURGO ====
' Soil properties of a series from SSURGO, through USDA-NRCS Soil Data Access
' (the database behind Web Soil Survey). For every Illinois map unit in which
' the series is a major component:
'   * profile depth: the shallowest restrictive layer that limits water
'     movement (abrupt textural changes don't count), or else the bottom of
'     the soil description;
'   * hydraulic conductivity: Ksat (ksat_r) thickness-weighted from the surface
'     to that depth;
'   * drainable porosity: saturated water content minus water content at
'     1/3 bar (wsatiated_r - wthirdbar_r), thickness-weighted to that depth;
' then averaged over the map units, weighted by the series' acres in each
' (component % x map unit acres). If the series is not a major component of
' any Illinois map unit, its minor components are used, then its map units in
' all states, then the first word of the name ("Houghton peat" -> Houghton).
' The drainage group and the other table values are kept.
Private Sub ApplySsurgo(ByVal soil As String)
    Dim ws As Worksheet, r As Variant, nm As String, note As String
    Dim k As Double, dp As Double, depthFt As Double, j As Integer
    Dim states As Variant, majors As Variant
    Set ws = SpacingSheet
    states = Array("IL", "IL", "US")
    majors = Array(True, False, True)
    Application.StatusBar = "Getting SSURGO soil properties for " & soil & " ..."
    Application.Cursor = xlWait
    On Error GoTo Failed

    nm = soil
    For j = 0 To 2
        r = SsurgoQuery(nm, CStr(states(j)), CBool(majors(j)))
        If Not IsEmpty(r) Then Exit For
    Next j
    If IsEmpty(r) And BaseSeries(soil) <> soil Then
        nm = BaseSeries(soil)
        For j = 0 To 2
            r = SsurgoQuery(nm, CStr(states(j)), CBool(majors(j)))
            If Not IsEmpty(r) Then Exit For
        Next j
    End If
    Application.Cursor = xlDefault
    Application.StatusBar = False

    If IsEmpty(r) Then
        ws.Range("SoilFileName") = "No SSURGO data: table values"
        SetNote "SSURGO has no Ksat data for " & soil & " (Illinois or other states), so the " & _
            "Illinois soils table values are shown."
        MsgBox "SSURGO has no soil property data for " & soil & "." & vbLf & _
            "The values from the Illinois soils table are shown instead.", vbInformation, "SSURGO Soil Properties"
        Exit Sub
    End If

    ' r: components, map units, acres, Ksat (um/s), drainable porosity, depth (cm)
    k = Val(r(3)) * 86400# / 1000000# / 0.3048        ' um/s -> ft/day
    depthFt = Val(r(5)) / 30.48
    ws.Range("Conductivity") = Round(k, 3)
    If r(4) <> "" Then
        dp = Val(r(4))
        ws.Range("DPorosity") = Round(dp, 3)
    End If
    ws.Range("MSDepth") = Round(depthFt, 1)
    ws.Range("SSDepth") = Round(depthFt, 1)

    ws.Range("SoilFileName") = "SSURGO" & IIf(nm <> soil, " (" & nm & ")", "") & ": " & r(1) & _
        IIf(j = 2, " US", " IL") & " map units" & IIf(j = 1, " (minor)", "")
    note = "SSURGO soil properties of " & nm & IIf(nm <> soil, " (for " & soil & ")", "") & _
        ", from USDA-NRCS Soil Data Access:" & vbLf & _
        "- " & r(1) & " map units" & Choose(j + 1, " in Illinois where it is a major component", _
            " in Illinois (only as a minor component)", _
            " in all states where it is a major component (none in Illinois)") & _
        ", " & Format(Val(r(2)), "#,##0") & " acres." & vbLf & _
        "- Hydraulic conductivity " & Format(k, "0.000") & " ft/day: Ksat thickness-weighted from the surface to the profile depth." & vbLf & _
        "- Drainable porosity " & IIf(r(4) <> "", Format(dp, "0.000") & ": saturated water content minus water content at 1/3 bar", _
            "not in SSURGO; the table value is kept") & "." & vbLf & _
        "- Profile depth " & Format(depthFt, "0.0") & " ft: the shallowest restrictive layer, or else the bottom of the soil description." & vbLf & _
        "Each is averaged over the map units, weighted by the series' acres in each."
    SetNote note
    Exit Sub
Failed:
    Application.Cursor = xlDefault
    Application.StatusBar = False
    ws.Range("SoilFileName") = "SSURGO unavailable: table values"
    SetNote "Soil Data Access could not be reached (" & Err.Description & "), so the Illinois soils table values are shown."
    MsgBox "Could not get SSURGO soil properties from USDA Soil Data Access:" & vbLf & Err.Description & vbLf & vbLf & _
        "The values from the Illinois soils table are shown instead. Check the internet connection and pick " & _
        SRC_SSURGO & " again.", vbExclamation, "SSURGO Soil Properties"
End Sub

Private Sub SetNote(ByVal txt As String)
    With SpacingSheet.Range("SoilFileName")
        .ClearComments
        .AddComment txt
        .Comment.Shape.Width = 330
        .Comment.Shape.Height = 150
    End With
End Sub

' "Houghton peat" -> "Houghton", "Selma_bedrock" -> "Selma"
Private Function BaseSeries(ByVal soil As String) As String
    Dim p As Long
    BaseSeries = soil
    p = InStr(soil, "_")
    If p > 1 Then BaseSeries = Left$(soil, p - 1)
    p = InStr(BaseSeries, " ")
    If p > 1 Then BaseSeries = Left$(BaseSeries, p - 1)
End Function

' One row (components, map units, acres, Ksat um/s, drainable porosity, depth cm)
' for the series' components in Illinois (state "IL") or all states ("US");
' Empty if none has Ksat data
Private Function SsurgoQuery(ByVal soil As String, ByVal state As String, ByVal majorOnly As Boolean) As Variant
    Dim sql As String, n As String, th As String, row As Variant
    n = Replace(soil, "'", "''")
    th = "(case when h.hzdepb_r<lim.dcm then h.hzdepb_r else lim.dcm end)-h.hzdept_r"
    sql = "select count(*), count(distinct mukey), sum(w), sum(w*k)/sum(w), " & _
        "sum(w*dp)/nullif(sum(case when dp is not null then w end),0), sum(w*dcm)/sum(w) from (" & _
        "select c.cokey, mu.mukey, c.comppct_r*mu.muacres/100.0 as w, lim.dcm, " & _
        "sum(case when h.ksat_r is not null then h.ksat_r*t.th end)/nullif(sum(case when h.ksat_r is not null then t.th end),0) as k, " & _
        "sum(case when h.wsatiated_r is not null and h.wthirdbar_r is not null then (h.wsatiated_r-h.wthirdbar_r)/100.0*t.th end)" & _
        "/nullif(sum(case when h.wsatiated_r is not null and h.wthirdbar_r is not null then t.th end),0) as dp " & _
        "from legend l join mapunit mu on mu.lkey=l.lkey join component c on c.mukey=mu.mukey " & _
        "cross apply (select coalesce((select min(r.resdept_r) from corestrictions r where r.cokey=c.cokey " & _
        "and r.resdept_r is not null and (r.reskind is null or r.reskind not in " & _
        "('Abrupt textural change','Strongly contrasting textural stratification'))), " & _
        "(select max(h2.hzdepb_r) from chorizon h2 where h2.cokey=c.cokey)) as dcm) lim " & _
        "join chorizon h on h.cokey=c.cokey and h.hzdept_r<lim.dcm " & _
        "cross apply (select " & th & " as th) t " & _
        "where c.compname='" & n & "'" & IIf(state = "IL", " and l.areasymbol like 'IL%'", "") & _
        IIf(majorOnly, " and c.majcompflag='Yes'", "") & _
        " group by c.cokey, mu.mukey, c.comppct_r, mu.muacres, lim.dcm" & _
        ") x where k is not null and w > 0"
    row = SdaFirstRow(sql)
    If IsEmpty(row) Then Exit Function
    If UBound(row) < 5 Then Exit Function
    If Val(row(0)) = 0 Or row(3) = "" Or row(5) = "" Then Exit Function
    SsurgoQuery = row
End Function

' POST a query to Soil Data Access; the first row of the result as an array of
' strings ("" for null), or Empty if there is no row
Private Function SdaFirstRow(ByVal sql As String) As Variant
    Dim http As Object, body As String, resp As String, p As Long, q As Long, inner As String
    Dim parts() As String, i As Long
    body = "{""query"":""" & Replace(Replace(sql, "\", "\\"), """", "\""") & """,""format"":""JSON""}"
    On Error Resume Next
    Set http = CreateObject("MSXML2.XMLHTTP.6.0")
    If http Is Nothing Then Set http = CreateObject("MSXML2.ServerXMLHTTP.6.0")
    On Error GoTo 0
    If http Is Nothing Then Err.Raise vbObjectError + 700, , "No HTTP component (MSXML2) on this computer."
    http.Open "POST", SDA_URL, False
    http.setRequestHeader "Content-Type", "application/json"
    http.send body
    If http.Status <> 200 Then
        Err.Raise vbObjectError + 701, , "Soil Data Access answered " & http.Status & ": " & Left$(CStr(http.responseText), 300)
    End If
    resp = CStr(http.responseText)
    ' {"Table":[["57","57","1249889.180000","9.70","0.139","152.03"]]}
    p = InStr(resp, "[[")
    If p = 0 Then Exit Function
    q = InStr(p, resp, "]")
    If q = 0 Then Exit Function
    inner = Mid$(resp, p + 2, q - p - 2)
    parts = Split(inner, ",")
    For i = LBound(parts) To UBound(parts)
        parts(i) = Trim$(parts(i))
        If parts(i) = "null" Then parts(i) = "" Else parts(i) = Replace(parts(i), """", "")
    Next i
    SdaFirstRow = parts
End Function

'=================================================== SUBIRRIGATION LEVELS ====
' Subirrigation water levels from soil properties, after USDA-NRCS NEH Part
' 624, Chapter 10 (Water Table Control), as in the SSURGO drainage soil map
' plugin:
'   * water level over the drains (Hw): held below the effective root zone
'     plus a safety zone (B19, B20; 12 in and 9 in as in Examples 10-2, 10-4);
'   * lowest mid-drain water table (Hm): the effective root zone plus the depth
'     below it from which the soil can still supply the irrigation coefficient
'     (peak ET) by steady upward flow (the handbook's Figure 10-33, calculated):
'     dz = dh / (1 + q / K(h)) integrated from the water table (h = 0) up to
'     the root zone, where the roots hold the suction at 15,000 cm at most.
' K(h) is van Genuchten-Mualem with Rosetta 3's unsaturated K0 and L for each
' horizon of the soil's SSURGO profile (sand, silt, clay, bulk density), or
' Rosetta 3 class averages by texture if Rosetta can't be reached. The profile
' is the series' most extensive component in Illinois (then minor components,
' other states, the first word of the name, as for SSURGO Soil Properties).
Private Const SUB_NEH As String = "From soil properties (NEH 624, Chapter 10)"
Private Const SUB_ENTERED As String = "Values entered in the calculator"
Private Const ROSETTA_URL As String = "https://www.handbook60.org/api/v1/rosetta/3"
Private Const H_ROOT_CM As Double = 15000#

' profile of the last soil fetched (top, bottom cm; alpha 1/cm, n, K0 cm/day, L)
Private uSoil As String, uN As Long, uSrc As String, uDesc As String
Private uTop() As Double, uBot() As Double, uA() As Double, uNn() As Double, uK0() As Double, uL() As Double
Private hSteps() As Double, nSteps As Long

' "Subirrigation water levels" drop-down (B18, named SubMethod)
Public Sub EnsureSubDropdown()
    Dim ws As Worksheet, v As String
    Set ws = SpacingSheet
    On Error Resume Next
    v = CStr(ws.Range("SubMethod").Value)
    If Err.Number <> 0 Then Exit Sub
    On Error GoTo 0
    With ThisWorkbook.Worksheets("Soils")
        .Range("J1").Value = SUB_NEH
        .Range("J2").Value = SUB_ENTERED
    End With
    ThisWorkbook.Names.Add Name:="SubChoices", RefersTo:="=Soils!$J$1:$J$2"
    With ws.Range("SubMethod").MergeArea
        .Validation.Delete
        .Validation.Add Type:=xlValidateList, AlertStyle:=xlValidAlertStop, Formula1:="=SubChoices"
        .Validation.InCellDropdown = True
        .Validation.ErrorTitle = "Subirrigation water levels"
        .Validation.ErrorMessage = "Pick " & SUB_NEH & " or " & SUB_ENTERED & "."
    End With
    If v <> SUB_NEH And v <> SUB_ENTERED Then
        Application.EnableEvents = False
        ws.Range("SubMethod").Value = SUB_NEH
        Application.EnableEvents = True
    End If
End Sub

' True when the subirrigation water levels come from the soil's properties
Public Function SubFromSoil() As Boolean
    On Error Resume Next
    SubFromSoil = (CStr(SpacingSheet.Range("SubMethod").Value) <> SUB_ENTERED)
End Function

' Water levels for the current soil (heights above the drain, ft) for a drain
' depth (ft) and irrigation coefficient (in/day). False, with the reason in
' why, when there are none.
Public Function NehLevels(ByVal drainFt As Double, ByVal rateInDay As Double, _
                          hwFt As Double, hmFt As Double, why As String) As Boolean
    Dim ws As Worksheet, soil As String, rootIn As Double, safetyIn As Double
    Dim rootCm As Double, safetyCm As Double, drainCm As Double, supplyCm As Double, hw As Double, hm As Double
    Dim note As String
    Set ws = SpacingSheet
    soil = CStr(ws.Range("SoilName").Value)
    rootIn = Val(CStr(ws.Range("RootZone").Value))
    safetyIn = Val(CStr(ws.Range("SafetyZone").Value))
    If rootIn <= 0 Or safetyIn < 0 Then
        why = "Enter the effective root zone depth and safety zone (in) under Subirrigation water levels on the Spacing sheet."
        Exit Function
    End If
    rootCm = rootIn * 2.54: safetyCm = safetyIn * 2.54: drainCm = drainFt * 30.48
    hw = drainCm - (rootCm + safetyCm)
    If hw <= 0 Then
        why = "The drains (" & drainFt & " ft) are not below the effective root zone plus the safety zone (" & _
            (rootIn + safetyIn) & " in), so no water level can be held over them."
        Exit Function
    End If
    If Not LoadProfile(soil, why) Then Exit Function

    supplyCm = SupplyDepthCm(rootCm, rateInDay * 2.54)
    If supplyCm <= safetyCm Then
        why = soil & " can't supply " & rateInDay & " in/day by upward flow from below the safety zone (" & _
            Format(supplyCm / 2.54, "0.0") & " in below the effective root zone, against a " & safetyIn & _
            " in safety zone), so there is no allowable mid-drain sag and no subirrigation spacing." & vbLf & _
            "Choose " & SUB_ENTERED & " under Subirrigation water levels to enter the levels yourself."
        ws.Range("SubLevelsInfo").Value = soil & ": can't supply " & rateInDay & " in/day from below the safety zone."
        Exit Function
    End If
    hm = drainCm - (rootCm + supplyCm)
    If hm < 0 Then hm = 0: note = " (could fall to drain level)"
    hwFt = hw / 30.48: hmFt = hm / 30.48
    ws.Range("SubLevelsInfo").Value = "Levels used: " & Format(hwFt, "0.00") & " ft over the drains, mid-drain " & _
        Format(hmFt, "0.00") & " ft" & note & "; " & soil & " supplies " & rateInDay & " in/day from " & _
        Format(supplyCm / 2.54, "0.0") & " in below the root zone (profile " & uDesc & "; " & uSrc & ")."
    NehLevels = True
End Function

' SSURGO profile and unsaturated parameters of a soil (cached)
Private Function LoadProfile(ByVal soil As String, why As String) As Boolean
    Dim states As Variant, majors As Variant, j As Integer, nm As String, comp As Variant, rows As Variant
    If soil = uSoil And uN > 0 Then LoadProfile = True: Exit Function
    states = Array("IL", "IL", "US")
    majors = Array(True, False, True)
    Application.StatusBar = "Getting the SSURGO soil profile of " & soil & " ..."
    Application.Cursor = xlWait
    On Error GoTo Failed
    nm = soil
    For j = 0 To 5
        If j = 3 Then
            If BaseSeries(soil) = soil Then Exit For
            nm = BaseSeries(soil)
        End If
        comp = SdaFirstRow(ProfileCompSql(nm, CStr(states(j Mod 3)), CBool(majors(j Mod 3))))
        If Not IsEmpty(comp) Then
            If UBound(comp) >= 2 Then
                If comp(0) <> "" Then Exit For
            End If
        End If
        comp = Empty
    Next j
    If IsEmpty(comp) Then
        why = "SSURGO has no soil texture profile for " & soil & ", so the water levels can't be set from soil properties." & vbLf & _
            "Choose " & SUB_ENTERED & " under Subirrigation water levels to enter them yourself."
        GoTo Done
    End If
    rows = SdaRows("select hzdept_r, hzdepb_r, sandtotal_r, silttotal_r, claytotal_r, dbthirdbar_r from chorizon " & _
        "where cokey=" & CLng(Val(comp(0))) & " order by hzdept_r")
    If Not BuildLayers(rows) Then
        why = "The SSURGO profile of " & soil & " has no horizons with sand, silt and clay."
        GoTo Done
    End If
    uSoil = soil
    uDesc = comp(1) & " (" & comp(2) & ")"
    LoadProfile = True
Done:
    Application.Cursor = xlDefault
    Application.StatusBar = False
    Exit Function
Failed:
    why = "Could not get the soil profile from USDA Soil Data Access: " & Err.Description & vbLf & _
        "Check the internet connection, or choose " & SUB_ENTERED & " under Subirrigation water levels."
    Resume Done
End Function

' the series' most extensive component (cokey, map unit name, survey area)
Private Function ProfileCompSql(ByVal soil As String, ByVal state As String, ByVal majorOnly As Boolean) As String
    ProfileCompSql = "select top 1 c.cokey, mu.muname, l.areasymbol from legend l join mapunit mu on mu.lkey=l.lkey " & _
        "join component c on c.mukey=mu.mukey where c.compname='" & Replace(soil, "'", "''") & "'" & _
        IIf(state = "IL", " and l.areasymbol like 'IL%'", "") & IIf(majorOnly, " and c.majcompflag='Yes'", "") & _
        " and exists (select 1 from chorizon h where h.cokey=c.cokey and h.sandtotal_r is not null and h.claytotal_r is not null)" & _
        " order by c.comppct_r*mu.muacres desc, c.cokey"
End Function

' horizons -> layers with (alpha, n, K0, L) from Rosetta 3, or class averages
Private Function BuildLayers(rows As Variant) As Boolean
    Dim i As Long, k As Long, n As Long, sand As Double, silt As Double, clay As Double, tot As Double, bd As Double
    Dim body As String, withBd As Long, vg As Variant, p As Variant, useCls As Boolean
    Dim cnt As Long, nCls As Long
    If IsEmpty(rows) Then Exit Function
    n = UBound(rows) + 1
    ReDim uTop(0 To n - 1): ReDim uBot(0 To n - 1): ReDim uA(0 To n - 1): ReDim uNn(0 To n - 1)
    ReDim uK0(0 To n - 1): ReDim uL(0 To n - 1)
    Dim bdRow() As Long, sl() As Double, si() As Double, cl() As Double, bds() As Double
    ReDim bdRow(0 To n - 1): ReDim sl(0 To n - 1): ReDim si(0 To n - 1): ReDim cl(0 To n - 1): ReDim bds(0 To n - 1)
    k = -1
    For i = 0 To n - 1
        p = rows(i)
        If p(0) <> "" And p(1) <> "" And p(2) <> "" And p(3) <> "" And p(4) <> "" Then
            sand = Val(p(2)): silt = Val(p(3)): clay = Val(p(4)): tot = sand + silt + clay
            If Val(p(1)) > Val(p(0)) And tot > 0 Then
                k = k + 1
                uTop(k) = Val(p(0)): uBot(k) = Val(p(1))
                sl(k) = 100 * sand / tot: si(k) = 100 * silt / tot: cl(k) = 100 * clay / tot
                bds(k) = Val(p(5))
                SetClassParams k, TextureClass(sl(k), si(k), cl(k))
                If bds(k) > 0 Then
                    bdRow(withBd) = k: withBd = withBd + 1
                    body = body & IIf(body = "", "", ",") & "[" & Num(sl(k), 2) & "," & Num(si(k), 2) & "," & _
                        Num(cl(k), 2) & "," & Num(bds(k), 3) & "]"
                End If
            End If
        End If
    Next i
    uN = k + 1
    If uN = 0 Then Exit Function
    nCls = uN
    uSrc = "Rosetta 3 class averages"
    If withBd > 0 Then
        On Error Resume Next
        vg = RosettaParams("{""soildata"":[" & body & "]}")
        On Error GoTo 0
        If Not IsEmpty(vg) Then
            If UBound(vg) = withBd - 1 Then
                For i = 0 To withBd - 1
                    If SetRosettaParams(bdRow(i), vg(i)) Then cnt = cnt + 1
                Next i
                nCls = uN - cnt
                If nCls = 0 Then uSrc = "Rosetta 3" Else uSrc = "Rosetta 3, class averages for " & nCls & " horizons"
            End If
        End If
    End If
    BuildLayers = True
End Function

Private Function Num(ByVal x As Double, ByVal dec As Integer) As String
    Num = Trim$(Str$(Round(x, dec)))
    If Left$(Num, 1) = "." Then Num = "0" & Num
    If Left$(Num, 2) = "-." Then Num = "-0" & Mid$(Num, 2)
End Function

' Rosetta 3 rows are log10 estimates: theta_r, theta_s, log10(alpha), log10(n),
' log10(Ks), log10(K0), L. False (class averages kept) if K0 and L are missing,
' not numbers, or K0 is far above Ks.
Private Function SetRosettaParams(ByVal k As Long, p As Variant) As Boolean
    Dim la As Double, ln As Double, lks As Double, lko As Double, L As Double, i As Integer
    If UBound(p) < 6 Then Exit Function
    For i = 2 To 6
        If Not IsNumTok(CStr(p(i))) Then Exit Function
    Next i
    la = Val(p(2)): ln = Val(p(3)): lks = Val(p(4)): lko = Val(p(5)): L = Val(p(6))
    If ln <= 0 Or lko > lks + 1 Then Exit Function
    uA(k) = 10 ^ la: uNn(k) = 10 ^ ln: uK0(k) = 10 ^ lko: uL(k) = L
    SetRosettaParams = True
End Function

Private Function IsNumTok(ByVal s As String) As Boolean
    IsNumTok = (s Like "*[0-9]*") And Not (s Like "*[!0-9.eE+-]*")
End Function

' POST soil data to Rosetta 3; van_genuchten_params rows as arrays of strings
Private Function RosettaParams(ByVal body As String) As Variant
    Dim http As Object, resp As String, p As Long, q As Long, inner As String, rws() As String, i As Long
    Dim out() As Variant
    Set http = CreateObject("MSXML2.XMLHTTP.6.0")
    http.Open "POST", ROSETTA_URL, False
    http.setRequestHeader "Content-Type", "application/json"
    http.send body
    If http.Status <> 200 Then Exit Function
    resp = Replace(Replace(CStr(http.responseText), " ", ""), vbLf, "")
    p = InStr(resp, """van_genuchten_params"":[[")
    If p = 0 Then Exit Function
    p = p + Len("""van_genuchten_params"":[[")
    q = InStr(p, resp, "]]")
    If q = 0 Then Exit Function
    inner = Mid$(resp, p, q - p)
    rws = Split(inner, "],[")
    ReDim out(0 To UBound(rws))
    For i = 0 To UBound(rws)
        out(i) = Split(rws(i), ",")
    Next i
    RosettaParams = out
End Function

' all rows of a Soil Data Access query, as arrays of strings ("" for null)
Private Function SdaRows(ByVal sql As String) As Variant
    Dim http As Object, body As String, resp As String, p As Long, q As Long, inner As String
    Dim rws() As String, i As Long, j As Long, parts() As String, out() As Variant
    body = "{""query"":""" & Replace(Replace(sql, "\", "\\"), """", "\""") & """,""format"":""JSON""}"
    Set http = CreateObject("MSXML2.XMLHTTP.6.0")
    http.Open "POST", SDA_URL, False
    http.setRequestHeader "Content-Type", "application/json"
    http.send body
    If http.Status <> 200 Then Err.Raise vbObjectError + 701, , "Soil Data Access answered " & http.Status
    resp = CStr(http.responseText)
    p = InStr(resp, "[[")
    If p = 0 Then Exit Function
    q = InStr(p, resp, "]]")
    If q = 0 Then Exit Function
    inner = Mid$(resp, p + 2, q - p - 2)
    rws = Split(inner, "],[")
    ReDim out(0 To UBound(rws))
    For i = 0 To UBound(rws)
        parts = Split(rws(i), ",")
        For j = 0 To UBound(parts)
            parts(j) = Trim$(parts(j))
            If parts(j) = "null" Then parts(j) = "" Else parts(j) = Replace(parts(j), """", "")
        Next j
        out(i) = parts
    Next i
    SdaRows = out
End Function

'--- upward flux (as upflux.py of the SSURGO drainage soil map plugin)

' unsaturated conductivity (cm/day) at suction h (cm) of layer k, van Genuchten-Mualem
Private Function KUnsat(ByVal h As Double, ByVal k As Long) As Double
    Dim m As Double, se As Double, inner As Double
    m = 1# - 1# / uNn(k)
    se = (1# + (uA(k) * h) ^ uNn(k)) ^ (-m)
    If se <= 0# Then Exit Function
    inner = 1# - se ^ (1# / m)
    If inner < 0# Then inner = 0#
    KUnsat = uK0(k) * se ^ uL(k) * (1# - inner ^ m) ^ 2
End Function

Private Sub InitSteps()
    Dim x As Long
    If nSteps > 0 Then Exit Sub
    nSteps = Int(100 * Log(H_ROOT_CM) / Log(10#)) + 102       ' 0, then 10^(x/100) for x = -100 .. 417
    ReDim hSteps(0 To nSteps - 1)
    hSteps(0) = 0#
    For x = -100 To Int(100 * Log(H_ROOT_CM) / Log(10#))
        hSteps(x + 101) = 10# ^ (x / 100#)
    Next x
End Sub

Private Function LayerAt(ByVal depthCm As Double) As Long
    Dim k As Long
    For k = 0 To uN - 1
        If uTop(k) <= depthCm And depthCm < uBot(k) Then LayerAt = k: Exit Function
    Next k
    If depthCm < uTop(0) Then LayerAt = 0 Else LayerAt = uN - 1
End Function

' True if steady flux q (cm/day) from a water table at wt (cm) reaches the root zone at rootCm
Private Function Reaches(ByVal q As Double, ByVal wt As Double, ByVal rootCm As Double) As Boolean
    Dim need As Double, z As Double, i As Long, kk As Double
    need = wt - rootCm
    If need <= 0 Then Reaches = True: Exit Function
    For i = 0 To nSteps - 2
        kk = KUnsat(0.5 * (hSteps(i) + hSteps(i + 1)), LayerAt(wt - z))
        If kk < 1E-30 Then kk = 1E-30
        z = z + (hSteps(i + 1) - hSteps(i)) / (1# + q / kk)
        If z >= need Then Reaches = True: Exit Function
    Next i
End Function

' deepest water table below the effective root zone (cm) that still supplies q
Public Function SupplyDepthCm(ByVal rootCm As Double, ByVal q As Double) As Double
    Dim lo As Double, hi As Double, mid As Double, i As Long
    InitSteps
    lo = 0#: hi = 500#
    If Reaches(q, rootCm + hi, rootCm) Then SupplyDepthCm = hi: Exit Function
    If Not Reaches(q, rootCm + 0.5, rootCm) Then SupplyDepthCm = 0#: Exit Function
    For i = 1 To 40
        mid = 0.5 * (lo + hi)
        If Reaches(q, rootCm + mid, rootCm) Then lo = mid Else hi = mid
        If hi - lo < 0.1 Then Exit For
    Next i
    SupplyDepthCm = lo
End Function

' USDA texture class from sand, silt and clay (%)
Private Function TextureClass(ByVal sand As Double, ByVal silt As Double, ByVal clay As Double) As String
    If silt + 1.5 * clay < 15 Then
        TextureClass = "sand"
    ElseIf silt + 2 * clay < 30 Then
        TextureClass = "loamy sand"
    ElseIf (clay >= 7 And clay < 20 And sand > 52) Or (clay < 7 And silt < 50) Then
        TextureClass = "sandy loam"
    ElseIf clay >= 7 And clay < 27 And silt >= 28 And silt < 50 And sand <= 52 Then
        TextureClass = "loam"
    ElseIf silt >= 80 And clay < 12 Then
        TextureClass = "silt"
    ElseIf (silt >= 50 And clay >= 12 And clay < 27) Or (silt >= 50 And silt < 80 And clay < 12) Then
        TextureClass = "silt loam"
    ElseIf clay >= 20 And clay < 35 And silt < 28 And sand > 45 Then
        TextureClass = "sandy clay loam"
    ElseIf clay >= 27 And clay < 40 And sand > 20 And sand <= 45 Then
        TextureClass = "clay loam"
    ElseIf clay >= 27 And clay < 40 And sand <= 20 Then
        TextureClass = "silty clay loam"
    ElseIf clay >= 35 And sand > 45 Then
        TextureClass = "sandy clay"
    ElseIf clay >= 40 And silt >= 40 Then
        TextureClass = "silty clay"
    Else
        TextureClass = "clay"
    End If
End Function

' Rosetta 3 class-average unsaturated parameters: log10(alpha), log10(n), log10(K0), L
Private Sub SetClassParams(ByVal k As Long, ByVal cls As String)
    Dim v As Variant
    Select Case cls
        Case "sand": v = Array(-1.506, 0.425, 1.277, -0.868)
        Case "loamy sand": v = Array(-1.627, 0.257, 1.059, -0.791)
        Case "sandy loam": v = Array(-1.81, 0.17, 0.696, -0.766)
        Case "loam": v = Array(-2.104, 0.151, 0.217, -0.434)
        Case "silt loam": v = Array(-2.371, 0.18, 0.001, 0.152)
        Case "silt": v = Array(-2.439, 0.214, 0.065, 0.496)
        Case "sandy clay loam": v = Array(-1.848, 0.127, 0.43, -1.144)
        Case "clay loam": v = Array(-2.115, 0.128, 0.043, -0.66)
        Case "silty clay loam": v = Array(-2.34, 0.147, -0.168, -0.138)
        Case "sandy clay": v = Array(-1.841, 0.106, 0.316, -1.56)
        Case "silty clay": v = Array(-2.221, 0.127, -0.122, -0.494)
        Case Else: v = Array(-1.985, 0.101, 0.077, -1.403)
    End Select
    uA(k) = 10 ^ v(0): uNn(k) = 10 ^ v(1): uK0(k) = 10 ^ v(2): uL(k) = v(3)
End Sub
