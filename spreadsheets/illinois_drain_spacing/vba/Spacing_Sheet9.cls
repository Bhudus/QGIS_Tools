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
        If IsError(i) Then i = 56
    End If
    LoadSoil CLng(i)
End Sub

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
