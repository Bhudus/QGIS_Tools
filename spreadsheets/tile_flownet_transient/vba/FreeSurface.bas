Attribute VB_Name = "FreeSurface"
'==============================================================================
' FreeSurface  (Tile_Flownet.xlsm v2 and Tile_Flownet_Transient.xlsm v1;
'              US customary units: ft, in, in/hr, in/day)
' 2-D steady free-surface (water table) flow to and from parallel tile drains:
' DRAINAGE on the "Flow net" sheet (recharge to the drains, compared with
' Hooghoudt's equation) and SUBIRRIGATION on the "Subirrigation" sheet (the
' drains held at a water level supply the ET; the drawdown midway is
' computed and compared with inverse Hooghoudt), each with its flow net.
'
' MACROS
'   SolveFreeSurface    drainage: solve, write the results, draw the flow net
'   SolveTransient      daily rain and ET: the water table day by day, with
'                       the drains free or held at a level (Transient sheet;
'                       see SHEET "Transient" below)
'   ShowDay             water table and flow net on the day in J7 of Transient
'   SolveSubirrigation  subirrigation: the same on the Subirrigation sheet
'                       (created on first use with the site inputs of Flow net)
'   DrawFlowNet         redraw the flow net of the ACTIVE sheet (Flow net or
'                       Subirrigation) from its last solution only (after
'                       changing the exaggeration, the number of lines or the
'                       full-spacing switch) - no new solve
'
' SHEET "Flow net"
'   Inputs (column C; defaults are written only into empty cells)
'     C2  L       drain spacing (ft)
'     C3  drain depth below the ground surface (ft)
'     C4  depth to the impermeable layer below the ground surface (ft)
'         -> the model's D (drain level above the impermeable layer) = C4 - C3,
'            and the ground surface is C4 above the impermeable layer
'     C5  m       water-table height midway between the drains, above drain
'                 level (ft); at most C3, or the water table is above ground
'     C6  r0      drain RADIUS (in) - a 4-inch tile is r0 = 2 in
'     C7  K       hydraulic conductivity, single value (in/hr)
'     C8  Nx      columns across the half spacing at the coarse spacing
'                 (spacing S/(Nx-1)); more are added toward the drain
'     C9  dz      vertical grid step (ft); keep <= r0/3, ideally dividing D and m
'     C10 tolerance on the free-surface condition, max |H - y| (ft)
'     C11 maximum outer (free-surface) iterations
'     C12 Omega   relaxation for the water-table update (0.5)
'     C13 TRUE = K by layer from the table below; FALSE = single K (C7)
'     C14 write raster files for H and Psi (TRUE/FALSE)
'     C15 raster folder (blank = this workbook's folder)
'     C16 vertical exaggeration of the flow net (default 10)
'     B19:C?  K by layer: depth to the BOTTOM of each layer below the
'         ground surface (ft) and its K (in/hr), from the top down, until a
'         blank row.  Nodes below the last layer take the last layer's K.
'   Flow net drawing
'     J3  number of equal head drops (equipotentials = J3 - 1 lines)
'     J4  number of equal flow channels (streamlines = J4 - 1 lines)
'     J5  TRUE = full spacing, drain to drain (mirrored); FALSE = half
'   Results  I21:J44 (D, de, q numerical / Hooghoudt / Dupuit in in/day,
'     ratio, water table vs ellipse, iterations, drain inflow and drain
'     inflow / (q*S) - should be 1 - Psi range, grid, Kb and Ka, residuals,
'     free-surface status, K used, Omega used, nodes in the drain, change
'     in q, raster files).
'   Water-table profile  E:G (x, y numerical, y Dupuit ellipse), plotted
'     by the "Water table profile" chart.
'   Flow net chart  "Flow net chart", top-left at L2, redrawn on every run.
' SHEET "Grids" (created by the macro): head, stream function and K at every
'   node of the solution grid, and the water table; DrawFlowNet reads these.
' SHEET "Flow net data" (created by the macro): the plotted lines.
'
' SHEET "Subirrigation" (created by SolveSubirrigation; same layout as Flow net)
'   C2:C4, C6:C16, B19:C?, J3:J5  as on Flow net (copied from it when the sheet
'         is created; edit them freely afterwards)
'   C5    water level held at the drains by the control structure, depth below
'         the ground surface (ft) -> Hw = C4 - C5 above the impermeable layer;
'         it must be above the bottom of the drain (C5 < C3 + r0)
'   C17   irrigation coefficient: the ET rate the drains must supply (in/day)
'   Results I21:J44: Hw; the drawdown midway (numerical); the water table
'         midway (depth below ground and height above drain level); the
'         drawdown from inverse Hooghoudt, q L^2 = 8 Kb d m + 4 Ka m (2 hw - m)
'         with hw the water level above the drain (as in the Drain spacing
'         recalculator), and with d = D (Dupuit); their ratio; the supply from
'         the drain and supply / (ET * S) - should be 1 - and the checks as
'         for drainage.  If the drains cannot supply the ET at this spacing
'         (no steady water table: it falls to the impermeable layer), the
'         status says so; inverse Hooghoudt then has no solution either.
'   Profile E:G: x, y numerical, y Dupuit (h^2 = Hw^2 - (q/K)(S^2 - x^2)),
'         charted as "Water table shape (subirrigation)".
'   Sheets "Subirrigation grids" and "Subirrigation net data" as for drainage;
'   raster files Subirrigation_Head / _Psi (.asc, .grd).
'   The stream function is negative (flow away from the drain); streamlines
'   are labelled with its size, the flow from the drain (ft2/day).
'
' METHOD (unchanged from FreeSurface.bas)
'   Half spacing by symmetry: x = 0 midway between the drains, x = S = L/2
'   the drain plane, z = 0 the impermeable layer.  Finite volumes on a grid
'   refined toward the drain (columns shrink by 1.2 per column down to
'   min(dz, r0/3)); the drain is the quarter disc of radius r0 around
'   (S, D), held at H = D.  Recharge q enters as a uniform flux through the
'   water table, so the drain is the only outlet.  For a trial water table
'   the head per unit recharge is solved exactly (banded direct solve), q
'   is set so the head at the midpoint of the water table is D + m, and the
'   water table is moved toward the head found on it (H = z) until they
'   agree to the tolerance.  The stream function is summed from the
'   computed flows; it is blank inside the drain, so streamlines end there.
'
' FLOW NET DRAWING
'   Equipotentials are contours of head at J3 - 1 equal steps between the
'   drain head D and the head at the midpoint D + m; streamlines are
'   contours of the stream function at J4 - 1 equal steps between 0 and
'   its maximum.  Contours are traced by marching squares on the solution
'   grid (a cell is used when its four nodes have values; saddle cells are
'   split by the cell-centre value) and the pieces are joined into
'   polylines.  They are plotted as XY scatter lines with gaps between
'   polylines.  The vertical exaggeration is applied through the chart's
'   proportions: the plot area is sized so that one foot up is drawn C16
'   times longer than one foot across, so the axes stay in real feet (and
'   the drain, a circle, is drawn as a tall ellipse).  At exaggeration 1 the
'   cells of a square net look square.  Each equipotential is labelled with
'   its head at its highest point; each streamline with its stream function
'   value (ft2/day) where it meets the water table (its point nearest the
'   midpoint) - on the left half when the full spacing is shown, below the
'   line otherwise.  Labels that would crowd the previous one are skipped.
'
' SUBIRRIGATION METHOD
'   As for drainage, except: the drain nodes (the drain disc at or below the
'   water level) are held at Hw; the flux through the water table is the
'   known ET, upward, so H = Hw - q * Phi with no scaling; the water table is
'   free everywhere except over the drain opening at the water level (when
'   the drain is not submerged), and is not allowed above Hw or below one
'   grid step.  The drawdown is Hw - y(0).
'
' VERIFICATION
'   Solver: unchanged numerical routines, checked earlier statement for
'   statement against Python (agreement 1e-12, drain inflow / (q*S) = 1).
'   Subirrigation: prototyped in Python first; default case drawdown 0.923 ft
'   against 0.927 ft by inverse Hooghoudt (ratio 0.996), supply / (ET*S) = 1,
'   within 1-2.5% of inverse Hooghoudt across grid refinement, drain sizes and
'   a water level just above the drain.
'   Flow net: the contouring and joining were ported to Python and checked
'   on this workbook's inputs.  This code has NOT been run in Excel; Excel-
'   only problems (compile errors, chart formatting) can only show up there.
'
' SHEET "Transient" (Tile_Flownet_Transient.xlsm; created by SolveTransient)
'   C2:C4, C6, C7, C8, C9, C13, C16, B19:C?, J3:J5  as on Flow net
'     C5  initial water table midway, depth below ground (ft) (the start is
'         the Dupuit ellipse from drain level at the drain to this depth)
'     C10 drainable porosity Sy (fraction)
'     C11 largest water-table move per time step (ft); a day is split into
'         shorter steps (down to 1/256 day) to stay below it
'     C12 ET is taken in full while the water table is within C12 ft of the
'         ground, tapering linearly to zero at C14 ft (extinction depth)
'     J7  day to show; the "Day slider" scroll bar below it is linked to J7
'         and runs ShowDay
'   Results I20:K35 (water balance for the period, SEW30, shallowest water
'     table, grid, steps), the flow net for the selected day at L2, its water
'     table and the starting one in E:G and the profile chart, and the
'     "Rain and drain flow" and "Water table" charts below the flow net.
' SHEET "Daily weather": A date (optional), B rain (in), C ET (in/day), D
'   water level held at the drains (ft below ground; blank = free drainage),
'   one row per day from row 2 until B is blank.
' SHEETS "Daily results", "Profiles" (water table at every column at the end
'   of each day), "Transient grids" and "Transient net data" (created).
'==============================================================================
Option Explicit

' Unit conversions (internal units are ft and ft/day)
Private Const FTDAY_PER_INHR As Double = 2#      ' 1 in/hr = 24 in/day = 2 ft/day
Private Const IN_PER_FT As Double = 12#
Private Const SHEET_MAIN As String = "Flow net"
Private Const SHEET_GRIDS As String = "Grids"
Private Const SHEET_NETDATA As String = "Flow net data"
Private Const CHART_NET As String = "Flow net chart"
Private Const CHART_PROFILE As String = "Water table profile"
Private Const SHEET_SUB As String = "Subirrigation"
Private Const SHEET_SUBGRIDS As String = "Subirrigation grids"
Private Const SHEET_SUBDATA As String = "Subirrigation net data"
Private Const SHEET_TR As String = "Transient"
Private Const SHEET_WX As String = "Daily weather"
Private Const SHEET_TRRES As String = "Daily results"
Private Const SHEET_TRPROF As String = "Profiles"
Private Const SHEET_TRGRIDS As String = "Transient grids"
Private Const SHEET_TRDATA As String = "Transient net data"
Private Const CHART_TRFLOW As String = "Rain and drain flow chart"
Private Const CHART_TRWT As String = "Water table chart"

Public Sub SolveFreeSurface()
    Dim ws As Worksheet, wg As Worksheet
    Dim L As Double, D As Double, m As Double, r0 As Double
    Dim DrainDepth As Double, ImpDepth As Double, Ground As Double, Exag As Double
    Dim Ksingle As Double, dz As Double, Converge As Double, Omega As Double
    Dim Nx As Long, Nz As Long, MaxOuter As Long
    Dim UseVarK As Boolean, WriteRas As Boolean, RasDir As String, RasNote As String
    Dim nLay As Long, LayBot() As Double, LayK() As Double, DepthBelow As Double, iL As Long
    Dim S As Double, y0 As Double, NxIn As Long, dxMin As Double
    Dim i As Long, j As Long, it As Long
    Dim x() As Double, w() As Double, z() As Double, Y() As Double, Yell() As Double
    Dim Ynew() As Double, Resid() As Double, Hs() As Double
    Dim H() As Double, Phi() As Double, Psi() As Double, Pv() As Double, Fh() As Double
    Dim K() As Double
    Dim Active() As Boolean, IsDrain() As Boolean, PsiOK() As Boolean, FixedY() As Boolean
    Dim JTop() As Long
    Dim Rmax As Double, Kmean As Double, RPrev As Double
    Dim de As Double, Kb As Double, Ka As Double, xHoo As Double
    Dim qHoo As Double, qDup As Double, qNum As Double
    Dim MaxDiffY As Double, DrainCap As Double, PsiMax As Double
    Dim OuterIt As Long, SurfConverged As Boolean, nDrain As Long
    Dim xl As Double, xr As Double, t As Double, acc As Double, PhiMid As Double
    Dim i2 As Long, j2 As Long, nb As Long
    Dim nBelow As Long, nAbove As Long
    Dim OmegaEff As Double, OmegaMin As Double, HRes As Double, HSolves As Long
    Dim qHist() As Double, qSteady As Double, SurfStatus As String
    Dim nR As Long, dxr As Double, FR() As Double, VR() As Boolean
    Dim rH As Long, rPsi As Long, rK As Long
    Dim arr() As Variant, Msg As String, v As Variant

    '--- sheets ----------------------------------------------------------------
    On Error Resume Next
    Set ws = ThisWorkbook.Worksheets(SHEET_MAIN)
    On Error GoTo 0
    If ws Is Nothing Then
        Set ws = ThisWorkbook.Worksheets.Add(Before:=ThisWorkbook.Worksheets(1))
        ws.Name = SHEET_MAIN
    End If

    '--- inputs (defaults only where a cell is empty) --------------------------
    If ws.Range("C2").Value = "" Then ws.Range("C2").Value = 66      ' L (ft)
    If ws.Range("C3").Value = "" Then ws.Range("C3").Value = 3       ' drain depth (ft)
    If ws.Range("C4").Value = "" Then ws.Range("C4").Value = 7       ' depth to impermeable layer (ft)
    If ws.Range("C5").Value = "" Then ws.Range("C5").Value = 1.5     ' m (ft)
    If ws.Range("C6").Value = "" Then ws.Range("C6").Value = 2       ' r0 (in)
    If ws.Range("C7").Value = "" Then ws.Range("C7").Value = 1.5     ' K (in/hr)
    If ws.Range("C8").Value = "" Then ws.Range("C8").Value = 51      ' Nx
    If ws.Range("C9").Value = "" Then ws.Range("C9").Value = 0.05    ' dz (ft)
    If ws.Range("C10").Value = "" Then ws.Range("C10").Value = 0.003 ' tolerance (ft)
    If ws.Range("C11").Value = "" Then ws.Range("C11").Value = 30    ' MaxOuter
    If ws.Range("C12").Value = "" Then ws.Range("C12").Value = 0.5   ' Omega
    If ws.Range("C13").Value = "" Then ws.Range("C13").Value = False ' use K by layer
    If ws.Range("C14").Value = "" Then ws.Range("C14").Value = True  ' write raster files
    If ws.Range("C16").Value = "" Then ws.Range("C16").Value = 10    ' exaggeration
    If ws.Range("J3").Value = "" Then ws.Range("J3").Value = 10      ' head drops
    If ws.Range("J4").Value = "" Then ws.Range("J4").Value = 10      ' flow channels
    If ws.Range("J5").Value = "" Then ws.Range("J5").Value = True    ' full spacing
    ws.Range("A1").Value = "US units: ft, in, in/hr, in/day"
    ws.Range("B2").Value = "Drain spacing L (ft)"
    ws.Range("B3").Value = "Drain depth below ground surface (ft)"
    ws.Range("B4").Value = "Depth to impermeable layer below ground surface (ft)"
    ws.Range("B5").Value = "Water-table height midway, above drain level m (ft)"
    ws.Range("B6").Value = "Drain radius r0 (in)"
    ws.Range("B7").Value = "Conductivity K, single value (in/hr)"
    ws.Range("B8").Value = "Nx: columns across the half spacing at the coarse spacing (refined near the drain)"
    ws.Range("B9").Value = "Vertical step dz (ft)"
    ws.Range("B10").Value = "Tolerance on the water table, max |H - y| (ft)"
    ws.Range("B11").Value = "Max outer iterations"
    ws.Range("B12").Value = "Relaxation Omega for the water-table update (starting value)"
    ws.Range("B13").Value = "Use K by layer, table below (TRUE/FALSE)"
    ws.Range("B14").Value = "Write raster files for H and Psi (TRUE/FALSE)"
    ws.Range("B15").Value = "Raster folder (blank = this workbook's folder)"
    ws.Range("B16").Value = "Vertical exaggeration factor (flow net)"
    ws.Range("B18").Value = "Depth to bottom of layer below ground (ft)"
    ws.Range("C18").Value = "K (in/hr)"
    ws.Range("I2").Value = "Flow net drawing"
    ws.Range("I3").Value = "Number of equal head drops (equipotentials)"
    ws.Range("I4").Value = "Number of equal flow channels (streamlines)"
    ws.Range("I5").Value = "Show the full spacing, drain to drain (TRUE/FALSE)"
    ws.Range("I6").Value = "Redraw only: run DrawFlowNet (uses the last solution)"

    L = CDbl(ws.Range("C2").Value)
    DrainDepth = CDbl(ws.Range("C3").Value)
    ImpDepth = CDbl(ws.Range("C4").Value)
    m = CDbl(ws.Range("C5").Value)
    r0 = CDbl(ws.Range("C6").Value) / IN_PER_FT              ' in -> ft
    Ksingle = CDbl(ws.Range("C7").Value) * FTDAY_PER_INHR    ' in/hr -> ft/day
    NxIn = CLng(ws.Range("C8").Value)
    dz = CDbl(ws.Range("C9").Value)
    Converge = CDbl(ws.Range("C10").Value)
    MaxOuter = CLng(ws.Range("C11").Value)
    Omega = CDbl(ws.Range("C12").Value)
    UseVarK = CBool(ws.Range("C13").Value)
    WriteRas = CBool(ws.Range("C14").Value)
    Exag = CDbl(ws.Range("C16").Value)

    ' Depths are below the ground surface; the model works in height above
    ' the impermeable layer, so the ground is at z = ImpDepth and the drain
    ' level at z = D = ImpDepth - DrainDepth.
    D = ImpDepth - DrainDepth
    Ground = ImpDepth

    Msg = ""
    If L <= 0 Then Msg = Msg & vbCrLf & "- the drain spacing L (C2) must be positive"
    If DrainDepth <= 0 Then Msg = Msg & vbCrLf & "- the drain depth (C3) must be positive"
    If ImpDepth <= DrainDepth Then Msg = Msg & vbCrLf & "- the impermeable layer (C4) must be deeper than the drain (C3)"
    If m <= 0 Then Msg = Msg & vbCrLf & "- m (C5) must be positive"
    If m > DrainDepth Then Msg = Msg & vbCrLf & "- m (C5) puts the water table above the ground surface (m must be at most the drain depth, C3)"
    If r0 <= 0 Then Msg = Msg & vbCrLf & "- the drain radius (C6) must be positive"
    If r0 >= D And D > 0 Then Msg = Msg & vbCrLf & "- the drain radius (C6) must be smaller than the drain's height above the impermeable layer"
    If (Not UseVarK) And Ksingle <= 0 Then Msg = Msg & vbCrLf & "- K (C7) must be positive"
    If NxIn < 5 Then Msg = Msg & vbCrLf & "- Nx (C8) must be at least 5"
    If dz <= 0 Then Msg = Msg & vbCrLf & "- dz (C9) must be positive"
    If Converge <= 0 Then Msg = Msg & vbCrLf & "- the tolerance (C10) must be positive"
    If MaxOuter < 1 Then Msg = Msg & vbCrLf & "- MaxOuter (C11) must be at least 1"
    If Omega <= 0 Then Msg = Msg & vbCrLf & "- Omega (C12) must be positive"
    If Exag <= 0 Then Msg = Msg & vbCrLf & "- the exaggeration factor (C16) must be positive"

    ' K by layer: rows 19 down, until column B is blank
    nLay = 0
    ReDim LayBot(1 To 1), LayK(1 To 1)
    If UseVarK Then
        Do
            v = ws.Cells(19 + nLay, 2).Value
            If IsEmpty(v) Then Exit Do
            If Not IsNumeric(v) Then Exit Do
            nLay = nLay + 1
            ReDim Preserve LayBot(1 To nLay), LayK(1 To nLay)
            LayBot(nLay) = CDbl(v)
            v = ws.Cells(18 + nLay, 3).Value
            If IsEmpty(v) Then
                Msg = Msg & vbCrLf & "- layer " & nLay & " (row " & (18 + nLay) & ") has no K"
            ElseIf Not IsNumeric(v) Then
                Msg = Msg & vbCrLf & "- layer " & nLay & " (row " & (18 + nLay) & ") has a K that is not a number"
            ElseIf CDbl(v) <= 0 Then
                Msg = Msg & vbCrLf & "- layer " & nLay & " (row " & (18 + nLay) & ") has K <= 0"
            Else
                LayK(nLay) = CDbl(v) * FTDAY_PER_INHR
            End If
            If nLay > 1 Then
                If LayBot(nLay) <= LayBot(nLay - 1) Then _
                    Msg = Msg & vbCrLf & "- layer depths must increase down the table (row " & (18 + nLay) & ")"
            End If
        Loop
        If nLay = 0 Then Msg = Msg & vbCrLf & "- C13 is TRUE but the layer table (B19 down) is empty"
    End If
    If Msg <> "" Then
        MsgBox "Please check the inputs:" & Msg, vbExclamation
        Exit Sub
    End If

    S = L / 2
    y0 = D + m
    Nz = Int(y0 / dz - 0.000000001) + 2   ' top row z >= D+m (ceiling, even if dz does not divide D+m)

    '--- grid: coarse in the middle, refined toward the drain -----------------
    Nx = MakeXGrid(S, NxIn, dz, r0, x, dxMin)
    ReDim w(1 To Nx), z(1 To Nz)
    ReDim Y(1 To Nx), Yell(1 To Nx), Ynew(1 To Nx), Resid(1 To Nx), Hs(1 To Nx)
    ReDim H(1 To Nx, 1 To Nz), Phi(1 To Nx, 1 To Nz), Psi(1 To Nx, 1 To Nz)
    ReDim K(1 To Nx, 1 To Nz)
    ReDim Active(1 To Nx, 1 To Nz), IsDrain(1 To Nx, 1 To Nz), PsiOK(1 To Nx, 1 To Nz)
    ReDim FixedY(1 To Nx), JTop(1 To Nx)
    For j = 1 To Nz: z(j) = (j - 1) * dz: Next j
    For i = 1 To Nx
        If i = 1 Then
            w(i) = (x(2) - x(1)) / 2
        ElseIf i = Nx Then
            w(i) = (x(Nx) - x(Nx - 1)) / 2
        Else
            w(i) = (x(i + 1) - x(i - 1)) / 2
        End If
    Next i
    nDrain = 0
    For i = 1 To Nx
        FixedY(i) = (S - x(i) <= r0 + 0.000000000001)
        For j = 1 To Nz
            IsDrain(i, j) = ((x(i) - S) ^ 2 + (z(j) - D) ^ 2 <= r0 * r0 + 0.000000000001) And (z(j) <= D + 0.000000001)
            If IsDrain(i, j) Then nDrain = nDrain + 1
        Next j
    Next i

    '--- K: single value, or by layer (depth below ground = Ground - z) --------
    For i = 1 To Nx
        For j = 1 To Nz
            If UseVarK Then
                DepthBelow = Ground - z(j)
                K(i, j) = LayK(nLay)                   ' below the last layer: the last layer's K
                For iL = 1 To nLay
                    If DepthBelow <= LayBot(iL) + 0.000000001 Then K(i, j) = LayK(iL): Exit For
                Next iL
            Else
                K(i, j) = Ksingle
            End If
        Next j
    Next i
    Kmean = 0
    For i = 1 To Nx
        For j = 1 To Nz: Kmean = Kmean + K(i, j): Next j
    Next i
    Kmean = Kmean / (Nx * Nz)

    '--- first guess for the water table: the Dupuit ellipse ------------------
    For i = 1 To Nx
        Yell(i) = Sqr(Application.WorksheetFunction.Max(y0 * y0 - (y0 * y0 - D * D) / (S * S) * x(i) * x(i), D * D))
        Y(i) = Yell(i)
        If FixedY(i) Then Y(i) = D
    Next i
    Y(1) = y0

    '--- outer loop: solve for the head, move the water table to H = z ---------
    ' Recharge is a uniform flux q into the water table and the drain is the
    ' only outlet.  For a given water table the head above drain level is
    ' proportional to q, so one solve with unit recharge gives Phi =
    ' (H - D)/q, and q is the value that puts the head at the midpoint of the
    ' water table at D + m.  The water table is moved toward the head found
    ' on it until the two agree to within the tolerance.
    SurfConverged = False
    OmegaEff = Omega: OmegaMin = Omega / 8: RPrev = -1
    HSolves = 0
    ReDim qHist(1 To MaxOuter)
    SurfStatus = "NOT converged in " & MaxOuter & " outer iterations"
    Application.StatusBar = "Solving..."
    For it = 1 To MaxOuter
        OuterIt = it
        Application.StatusBar = "Solving: outer iteration " & it
        HRes = SolvePhi(x, w, z, Y, K, IsDrain, Nx, Nz, dz, Phi, Active, JTop)
        HSolves = HSolves + 1
        For i = 1 To Nx
            Hs(i) = Phi(i, JTop(i)) + (Y(i) - z(JTop(i))) / K(i, JTop(i))
        Next i
        qNum = m / Hs(1)
        Rmax = 0
        For i = 1 To Nx
            Hs(i) = D + qNum * Hs(i)
            If FixedY(i) Then Resid(i) = 0 Else Resid(i) = Hs(i) - Y(i)
            If Abs(Resid(i)) > Rmax Then Rmax = Abs(Resid(i))
        Next i
        qHist(it) = qNum
        If Rmax <= Converge Then
            SurfConverged = True
            SurfStatus = "converged (max |H - y| on the water table <= tolerance)"
            Exit For
        End If
        If it >= 10 Then
            If Abs(qHist(it) - qHist(it - 5)) <= 0.0001 * Abs(qHist(it)) Then
                SurfConverged = True
                SurfStatus = "steady at grid-noise level (q unchanged to 0.01%; max |H - y| = " & _
                             Format(Rmax, "0.0000") & " ft > tolerance)"
                Exit For
            End If
        End If
        If it > 1 And Rmax > RPrev And OmegaEff > OmegaMin * 1.0000001 Then OmegaEff = OmegaEff / 2
        RPrev = Rmax
        For i = 1 To Nx
            Ynew(i) = Y(i) + OmegaEff * Resid(i)
            If Ynew(i) < D Then Ynew(i) = D
            If FixedY(i) Then Ynew(i) = D
        Next i
        Ynew(1) = y0
        For i = 1 To Nx: Y(i) = Ynew(i): Next i
    Next it

    qSteady = -1
    If OuterIt >= 6 Then
        If qHist(OuterIt) <> 0 Then qSteady = Abs(qHist(OuterIt) - qHist(OuterIt - 5)) / Abs(qHist(OuterIt)) * 100
    End If

    '--- final head field for the final water table -----------------------------
    HRes = SolvePhi(x, w, z, Y, K, IsDrain, Nx, Nz, dz, Phi, Active, JTop)
    HSolves = HSolves + 1
    PhiMid = Phi(1, JTop(1)) + (Y(1) - z(JTop(1))) / K(1, JTop(1))
    qNum = m / PhiMid
    HRes = HRes * qNum
    For i = 1 To Nx
        For j = 1 To Nz
            If Active(i, j) Then H(i, j) = D + qNum * Phi(i, j) Else H(i, j) = 0
        Next j
    Next i
    Rmax = 0
    For i = 1 To Nx
        If Not FixedY(i) Then
            If Abs(H(i, JTop(i)) + qNum * (Y(i) - z(JTop(i))) / K(i, JTop(i)) - Y(i)) > Rmax Then _
                Rmax = Abs(H(i, JTop(i)) + qNum * (Y(i) - z(JTop(i))) / K(i, JTop(i)) - Y(i))
        End If
    Next i

    '--- drain inflow (should equal q * S) ---------------------------------------
    DrainCap = 0
    For i = 1 To Nx
        For j = 1 To Nz
            If IsDrain(i, j) And Active(i, j) Then
                If j = JTop(i) Then DrainCap = DrainCap + qNum * w(i)
                For nb = 1 To 4
                    Select Case nb
                        Case 1: i2 = i - 1: j2 = j
                        Case 2: i2 = i + 1: j2 = j
                        Case 3: i2 = i: j2 = j - 1
                        Case Else: i2 = i: j2 = j + 1
                    End Select
                    If i2 >= 1 And i2 <= Nx And j2 >= 1 And j2 <= Nz Then
                        If Active(i2, j2) And Not IsDrain(i2, j2) Then
                            DrainCap = DrainCap + FlowCond(i, j, i2, j2, x, w, z, Y, JTop, K, dz) * (H(i2, j2) - D)
                        End If
                    End If
                Next nb
            End If
        Next j
    Next i

    ' Hooghoudt: Kb = mean K below drain level, Ka = mean K above it
    Kb = 0: Ka = 0: nBelow = 0: nAbove = 0
    For i = 1 To Nx
        For j = 1 To Nz
            If Active(i, j) Then
                If z(j) <= D Then Kb = Kb + K(i, j): nBelow = nBelow + 1 Else Ka = Ka + K(i, j): nAbove = nAbove + 1
            End If
        Next j
    Next i
    If nBelow > 0 Then Kb = Kb / nBelow Else Kb = Kmean
    If nAbove > 0 Then Ka = Ka / nAbove Else Ka = Kmean
    de = EquivDepth(D, L, r0)
    xHoo = 2 * Application.WorksheetFunction.Pi() * D / L
    qHoo = (8 * Kb * de * m + 4 * Ka * m * m) / (L * L)
    qDup = (8 * Kmean * D * m + 4 * Kmean * m * m) / (L * L)

    MaxDiffY = 0
    For i = 1 To Nx
        If Abs(Y(i) - Yell(i)) > MaxDiffY Then MaxDiffY = Abs(Y(i) - Yell(i))
    Next i

    '--- stream function from the computed flows -------------------------------
    ReDim Fh(1 To Nx - 1, 1 To Nz), Pv(1 To Nx - 1, 1 To Nz)
    For i = 1 To Nx - 1
        acc = 0
        For j = 1 To Nz
            Fh(i, j) = 0
            If Active(i, j) And Active(i + 1, j) Then
                Fh(i, j) = FlowCond(i, j, i + 1, j, x, w, z, Y, JTop, K, dz) * (H(i, j) - H(i + 1, j))
            End If
            Pv(i, j) = acc + Fh(i, j) / 2
            acc = acc + Fh(i, j)
        Next j
    Next i
    PsiMax = 0
    For i = 1 To Nx
        For j = 1 To Nz
            PsiOK(i, j) = Active(i, j) And Not IsDrain(i, j)
            Psi(i, j) = 0
            If PsiOK(i, j) Then
                If i > 1 And i < Nx Then
                    xl = (x(i - 1) + x(i)) / 2: xr = (x(i) + x(i + 1)) / 2
                    t = (x(i) - xl) / (xr - xl)
                    Psi(i, j) = (1 - t) * Pv(i - 1, j) + t * Pv(i, j)
                End If
                If Psi(i, j) > PsiMax Then PsiMax = Psi(i, j)
            End If
        Next j
    Next i
    Application.StatusBar = "Writing results..."

    '--- results (I21:J44) --------------------------------------------------------
    ws.Range("J21:K44").ClearContents
    ws.Range("I20").Value = "Results"
    ws.Range("I21").Value = "Drain level above impermeable layer D = C4 - C3 (ft)"
    ws.Range("J21").Value = D
    ws.Range("I22").Value = "Equivalent depth de (ft)"
    ws.Range("J22").Value = de
    ws.Range("I23").Value = "Recharge q, numerical (in/day)"
    ws.Range("J23").Value = qNum * IN_PER_FT
    ws.Range("I24").Value = "q, Hooghoudt (in/day)"
    ws.Range("J24").Value = qHoo * IN_PER_FT
    ws.Range("I25").Value = "q, Dupuit, de = D (in/day)"
    ws.Range("J25").Value = qDup * IN_PER_FT
    ws.Range("I26").Value = "q numerical / q Hooghoudt"
    ws.Range("J26").Value = qNum / qHoo
    ws.Range("I27").Value = "Max |y - y_ellipse| (ft) (largest near the drain)"
    ws.Range("J27").Value = MaxDiffY
    ws.Range("I28").Value = "Outer iterations used"
    ws.Range("J28").Value = OuterIt
    ws.Range("I29").Value = "Head solves (total)"
    ws.Range("J29").Value = HSolves
    ws.Range("I30").Value = "Drain inflow, half spacing (ft2/day per ft of drain)"
    ws.Range("J30").Value = DrainCap
    ws.Range("I31").Value = "Drain inflow / (q * S) (should be 1)"
    If qNum <> 0 Then ws.Range("J31").Value = DrainCap / (qNum * S) Else ws.Range("J31").Value = "n/a (q = 0)"
    ws.Range("I32").Value = "Psi range (ft2/day)"
    ws.Range("J32").Value = PsiMax
    ws.Range("I33").Value = "Grid: columns (refined) / smallest dx (ft)"
    ws.Range("J33").Value = Nx
    ws.Range("K33").Value = dxMin
    ws.Range("I34").Value = "K below drain Kb (in/hr)"
    ws.Range("J34").Value = Kb / FTDAY_PER_INHR
    ws.Range("I35").Value = "K above drain Ka (in/hr)"
    ws.Range("J35").Value = Ka / FTDAY_PER_INHR
    ws.Range("I36").Value = "Max residual of the head equations, final solve (ft)"
    ws.Range("J36").Value = HRes
    ws.Range("I37").Value = "Free surface"
    ws.Range("J37").Value = SurfStatus
    ws.Range("I38").Value = "Water table: max |H - y| on the final surface (ft)"
    ws.Range("J38").Value = Rmax
    ws.Range("I39").Value = "x = 2*pi*D/L (de formula: series if x > 0.5)"
    ws.Range("J39").Value = xHoo
    ws.Range("I40").Value = "K used"
    If UseVarK Then ws.Range("J40").Value = "by layer (" & nLay & " layers)" Else ws.Range("J40").Value = "single value (C7)"
    ws.Range("I41").Value = "Relaxation Omega actually used"
    ws.Range("J41").Value = OmegaEff
    ws.Range("I42").Value = "Nodes inside the drain"
    ws.Range("J42").Value = nDrain
    If nDrain < 3 Then ws.Range("K42").Value = "few: lower dz or raise r0 to resolve the drain"
    ws.Range("I43").Value = "Change in q over the last 5 outer iterations (%)"
    If qSteady >= 0 Then ws.Range("J43").Value = qSteady Else ws.Range("J43").Value = "n/a (fewer than 6 iterations)"
    ws.Range("I44").Value = "Raster files"

    '--- water-table profile (E:G) -----------------------------------------------
    ws.Range("E1:G2000").ClearContents
    ws.Range("E1").Value = "x (ft)"
    ws.Range("F1").Value = "y, numerical (ft)"
    ws.Range("G1").Value = "y, ellipse (ft)"
    ReDim arr(1 To Nx, 1 To 3)
    For i = 1 To Nx
        arr(i, 1) = x(i): arr(i, 2) = Y(i): arr(i, 3) = Yell(i)
    Next i
    ws.Range("E2").Resize(Nx, 3).Value = arr

    '--- grids sheet: head, stream function and K at every node -------------------
    ' Layout (read back by DrawFlowNet): each block has a title row, a row
    ' of x values from column B, then one row per z (highest first) with z
    ' in column A.  Dry nodes are blank; Psi is blank inside the drain.
    Set wg = GetOrAddSheet(SHEET_GRIDS, ws)
    wg.Cells.ClearContents
    rH = 1
    rPsi = rH + Nz + 4
    rK = rPsi + Nz + 4
    WriteGridBlock wg, rH, "Head H (ft) - rows z (ft above the impermeable layer), columns x (ft from the midpoint)", _
                   H, Active, x, z, Nx, Nz, 1#
    WriteGridBlock wg, rPsi, "Stream function Psi (ft2/day) - blank inside the drain", _
                   Psi, PsiOK, x, z, Nx, Nz, 1#
    WriteGridBlock wg, rK, "Conductivity K (in/hr)", K, Active, x, z, Nx, Nz, 1# / FTDAY_PER_INHR
    ' also store the drain geometry and the water table for DrawFlowNet
    wg.Cells(rK + Nz + 4, 1).Value = "Water table y (ft) at each column"
    ReDim arr(1 To 1, 1 To Nx)
    For i = 1 To Nx: arr(1, i) = Y(i): Next i
    wg.Cells(rK + Nz + 5, 2).Resize(1, Nx).Value = arr
    wg.Cells(rK + Nz + 5, 1).Value = "y"

    '--- raster files ---------------------------------------------------------------
    If WriteRas Then
        RasDir = Trim$(CStr(ws.Range("C15").Value))
        If RasDir = "" Then RasDir = ThisWorkbook.Path
        If RasDir = "" Then
            RasNote = "not written: save the workbook first, or enter a folder in C15"
        ElseIf Not FolderExists(RasDir) Then
            RasNote = "not written: folder not found: " & RasDir
        Else
            If Right$(RasDir, 1) <> Application.PathSeparator Then RasDir = RasDir & Application.PathSeparator
            nR = CLng(S / dz + 0.5)
            If nR < 1 Then nR = 1
            dxr = S / nR
            ResampleToRaster H, Active, x, Y, z, Nx, Nz, nR, dxr, S, D, r0, D, True, FR, VR
            RasNote = WriteRaster(RasDir & "FreeSurface_Head", FR, VR, nR + 1, Nz, dxr, dz)
            If RasNote = "" Then
                ResampleToRaster Psi, PsiOK, x, Y, z, Nx, Nz, nR, dxr, S, D, r0, D, False, FR, VR
                RasNote = WriteRaster(RasDir & "FreeSurface_Psi", FR, VR, nR + 1, Nz, dxr, dz)
            End If
            If RasNote = "" Then RasNote = RasDir & "FreeSurface_Head.grd/.asc, FreeSurface_Psi.grd/.asc"
        End If
    Else
        RasNote = "not written (C14 = FALSE)"
    End If
    ws.Range("J44").Value = RasNote

    '--- charts ----------------------------------------------------------------------
    Application.StatusBar = "Drawing the flow net..."
    DrawFlowNetCore ws, SHEET_GRIDS, SHEET_NETDATA, False
    Application.StatusBar = False

    Msg = "Solution finished in " & OuterIt & " outer iterations." & vbCrLf & _
          "q (numerical) = " & Format(qNum * IN_PER_FT, "0.0000") & " in/day" & vbCrLf & _
          "q (Hooghoudt) = " & Format(qHoo * IN_PER_FT, "0.0000") & " in/day" & vbCrLf & _
          "Drain inflow / (q * S) = " & Format(DrainCap / (qNum * S), "0.0000") & vbCrLf & _
          "Free surface: " & SurfStatus
    If Not SurfConverged Then Msg = Msg & vbCrLf & vbCrLf & "Warning: the water table did NOT converge. " & _
           "Check J38 and J43: if q is still changing, raise MaxOuter or lower Omega."
    MsgBox Msg, vbInformation
End Sub

' Redraws the flow net from the last solution of the active sheet (Flow net
' or Subirrigation), e.g. after changing the exaggeration (C16), the number
' of head drops or flow channels (J3, J4) or the full-spacing switch (J5).
Public Sub DrawFlowNet()
    Dim nm As String
    nm = ""
    On Error Resume Next
    nm = ActiveSheet.Name
    On Error GoTo 0
    If nm = SHEET_SUB Or nm = SHEET_SUBGRIDS Or nm = SHEET_SUBDATA Then
        DrawFlowNetCore ThisWorkbook.Worksheets(SHEET_SUB), SHEET_SUBGRIDS, SHEET_SUBDATA, True
    ElseIf nm = SHEET_TR Or nm = SHEET_TRGRIDS Or nm = SHEET_TRDATA Or nm = SHEET_TRRES Or nm = SHEET_TRPROF Or nm = SHEET_WX Then
        ShowDay
    ElseIf Not SheetExists(SHEET_MAIN) And SheetExists(SHEET_TR) Then
        ShowDay
    Else
        DrawFlowNetCore ThisWorkbook.Worksheets(SHEET_MAIN), SHEET_GRIDS, SHEET_NETDATA, False
    End If
End Sub

Private Function SheetExists(ByVal nm As String) As Boolean
    Dim sh As Worksheet
    On Error Resume Next
    Set sh = ThisWorkbook.Worksheets(nm)
    On Error GoTo 0
    SheetExists = Not sh Is Nothing
End Function

Private Function GetOrAddSheet(ByVal nm As String, ByVal backTo As Worksheet) As Worksheet
    Dim sh As Worksheet
    On Error Resume Next
    Set sh = ThisWorkbook.Worksheets(nm)
    On Error GoTo 0
    If sh Is Nothing Then
        Set sh = ThisWorkbook.Worksheets.Add(After:=ThisWorkbook.Worksheets(ThisWorkbook.Worksheets.Count))
        sh.Name = nm
        backTo.Activate
    End If
    Set GetOrAddSheet = sh
End Function

' Writes one grid block: title row, x header row, then rows from the top z
' down; nodes where Valid is False are left blank.  Values are multiplied
' by Scale (for units).
Private Sub WriteGridBlock(ByVal wg As Worksheet, ByVal r As Long, ByVal title As String, _
                           ByRef F() As Double, ByRef Valid() As Boolean, ByRef x() As Double, _
                           ByRef z() As Double, ByVal Nx As Long, ByVal Nz As Long, ByVal Scale_ As Double)
    Dim i As Long, j As Long, a() As Variant
    wg.Cells(r, 1).Value = title
    ReDim a(1 To Nz + 1, 1 To Nx + 1)
    a(1, 1) = "z \ x"
    For i = 1 To Nx: a(1, i + 1) = x(i): Next i
    For j = 1 To Nz
        a(Nz - j + 2, 1) = z(j)
        For i = 1 To Nx
            If Valid(i, j) Then a(Nz - j + 2, i + 1) = F(i, j) * Scale_ Else a(Nz - j + 2, i + 1) = Empty
        Next i
    Next j
    wg.Cells(r + 1, 1).Resize(Nz + 1, Nx + 1).Value = a
End Sub

' Points the water-table profile chart at the current profile rows (which
' change with the number of columns) and labels it; creates the chart (at
' I46) if the sheet does not have one.
Private Sub UpdateProfileChart(ByVal ws As Worksheet, ByVal Nx As Long, ByVal IsSub As Boolean, _
                               Optional ByVal Name1 As String = "", Optional ByVal Name2 As String = "", _
                               Optional ByVal TitleText As String = "")
    Dim co As ChartObject, sr As Series
    On Error Resume Next
    Set co = ws.ChartObjects(CHART_PROFILE)
    On Error GoTo 0
    ' This chart is secondary: nothing here may stop a solve, so every step
    ' is allowed to fail quietly.
    On Error Resume Next
    If co Is Nothing Then
        Set co = ws.ChartObjects.Add(ws.Range("I46").Left, ws.Range("I46").Top, 430, 260)
        If co Is Nothing Then Exit Sub
        co.Name = CHART_PROFILE
        co.Chart.ChartType = xlXYScatterLinesNoMarkers
        Do While co.Chart.SeriesCollection.Count > 0
            co.Chart.SeriesCollection(1).Delete
            If Err.Number <> 0 Then Exit Do
        Loop
        Err.Clear
        Set sr = co.Chart.SeriesCollection.NewSeries
        sr.ChartType = xlXYScatterLinesNoMarkers
        Set sr = co.Chart.SeriesCollection.NewSeries
        sr.ChartType = xlXYScatterLinesNoMarkers
        Err.Clear
    End If
    With co.Chart
        If .SeriesCollection.Count >= 1 Then
            .SeriesCollection(1).XValues = ws.Range("E2").Resize(Nx, 1)
            .SeriesCollection(1).Values = ws.Range("F2").Resize(Nx, 1)
            If Name1 <> "" Then .SeriesCollection(1).Name = Name1 Else .SeriesCollection(1).Name = "Numerical"
        End If
        If .SeriesCollection.Count >= 2 Then
            .SeriesCollection(2).XValues = ws.Range("E2").Resize(Nx, 1)
            .SeriesCollection(2).Values = ws.Range("G2").Resize(Nx, 1)
            If Name2 <> "" Then
                .SeriesCollection(2).Name = Name2
            ElseIf IsSub Then
                .SeriesCollection(2).Name = "Dupuit"
            Else
                .SeriesCollection(2).Name = "Ellipse"
            End If
        End If
        .HasTitle = True
        If TitleText <> "" Then
            .ChartTitle.Text = TitleText
        ElseIf IsSub Then
            .ChartTitle.Text = "Water table shape (subirrigation)"
        Else
            .ChartTitle.Text = "Water table shape"
        End If
        .HasLegend = True
        .Legend.Position = xlLegendPositionBottom
        .Axes(xlCategory).HasTitle = True
        .Axes(xlCategory).AxisTitle.Text = "x (ft from the midpoint)"
        .Axes(xlValue).HasTitle = True
        .Axes(xlValue).AxisTitle.Text = "Height above impermeable layer (ft)"
    End With
    Err.Clear
    On Error GoTo 0
End Sub
'==============================================================================
' SUBIRRIGATION
' The drains are held at a water level Hw (set by the control structure)
' and supply the evapotranspiration q (the irrigation coefficient), which
' leaves upward through the water table.  The water table sags from the
' drain toward the midpoint; the drawdown midway is the result.
' The solver is the drainage solver with three differences: the drain
' nodes are held at Hw (the part of the drain disc at or below the water
' level), the flux through the water table is known (H = Hw - q * Phi, no
' scaling), and the water table is free everywhere except over the drain
' opening at the water level.
'==============================================================================
Public Sub SolveSubirrigation()
    Dim ws As Worksheet, wg As Worksheet
    Dim L As Double, D As Double, r0 As Double, Hw As Double, qET As Double
    Dim DrainDepth As Double, ImpDepth As Double, Ground As Double, WLDepth As Double
    Dim Ksingle As Double, dz As Double, Converge As Double, Omega As Double
    Dim Nx As Long, Nz As Long, MaxOuter As Long
    Dim UseVarK As Boolean, WriteRas As Boolean, RasDir As String, RasNote As String
    Dim nLay As Long, LayBot() As Double, LayK() As Double, DepthBelow As Double, iL As Long
    Dim S As Double, NxIn As Long, dxMin As Double, HalfW As Double
    Dim i As Long, j As Long, it As Long
    Dim x() As Double, w() As Double, z() As Double, Y() As Double, Ydup() As Double
    Dim Resid() As Double
    Dim H() As Double, Phi() As Double, Psi() As Double, Pv() As Double, Fh() As Double
    Dim K() As Double
    Dim Active() As Boolean, IsDrain() As Boolean, PsiOK() As Boolean, FixedY() As Boolean
    Dim JTop() As Long
    Dim Rmax As Double, Kmean As Double, RPrev As Double, Hsurf As Double, yNew As Double
    Dim de As Double, Kb As Double, Ka As Double, xHoo As Double
    Dim mNum As Double, mHoo As Double, mDup As Double, hwAbove As Double
    Dim Supply As Double, PsiAbs As Double
    Dim OuterIt As Long, SurfConverged As Boolean, nDrain As Long, NoSupply As Boolean
    Dim xl As Double, xr As Double, t As Double, acc As Double
    Dim i2 As Long, j2 As Long, nb As Long
    Dim nBelow As Long, nAbove As Long
    Dim OmegaEff As Double, OmegaMin As Double, HRes As Double, HSolves As Long
    Dim mHist() As Double, mSteady As Double, SurfStatus As String
    Dim nR As Long, dxr As Double, FR() As Double, VR() As Boolean
    Dim rH As Long, rPsi As Long, rK As Long
    Dim arr() As Variant, Msg As String, v As Variant, Created As Boolean

    '--- sheet (created on the first run, with the site inputs of Flow net) ----
    Set ws = GetSubSheet(Created)

    '--- inputs (defaults only where a cell is empty) --------------------------
    If ws.Range("C2").Value = "" Then ws.Range("C2").Value = 66
    If ws.Range("C3").Value = "" Then ws.Range("C3").Value = 3
    If ws.Range("C4").Value = "" Then ws.Range("C4").Value = 7
    If ws.Range("C5").Value = "" Then
        ' water level 1.5 ft above the drain, or halfway up to the ground for a shallow drain
        If CDbl(ws.Range("C3").Value) > 3 Then
            ws.Range("C5").Value = CDbl(ws.Range("C3").Value) - 1.5
        Else
            ws.Range("C5").Value = CDbl(ws.Range("C3").Value) / 2
        End If
    End If
    If ws.Range("C6").Value = "" Then ws.Range("C6").Value = 2
    If ws.Range("C7").Value = "" Then ws.Range("C7").Value = 1.5
    If ws.Range("C8").Value = "" Then ws.Range("C8").Value = 51
    If ws.Range("C9").Value = "" Then ws.Range("C9").Value = 0.05
    If ws.Range("C10").Value = "" Then ws.Range("C10").Value = 0.003
    If ws.Range("C11").Value = "" Then ws.Range("C11").Value = 60
    If ws.Range("C12").Value = "" Then ws.Range("C12").Value = 0.5
    If ws.Range("C13").Value = "" Then ws.Range("C13").Value = False
    If ws.Range("C14").Value = "" Then ws.Range("C14").Value = False
    If ws.Range("C16").Value = "" Then ws.Range("C16").Value = 10
    If ws.Range("C17").Value = "" Then ws.Range("C17").Value = 0.25
    If ws.Range("J3").Value = "" Then ws.Range("J3").Value = 10
    If ws.Range("J4").Value = "" Then ws.Range("J4").Value = 10
    If ws.Range("J5").Value = "" Then ws.Range("J5").Value = True
    ws.Range("A1").Value = "US units: ft, in, in/hr, in/day - SUBIRRIGATION"
    ws.Range("B2").Value = "Drain spacing L (ft)"
    ws.Range("B3").Value = "Drain depth below ground surface (ft)"
    ws.Range("B4").Value = "Depth to impermeable layer below ground surface (ft)"
    ws.Range("B5").Value = "Water level held at the drains (control structure), depth below ground (ft)"
    ws.Range("B6").Value = "Drain radius r0 (in)"
    ws.Range("B7").Value = "Conductivity K, single value (in/hr)"
    ws.Range("B8").Value = "Nx: columns across the half spacing at the coarse spacing (refined near the drain)"
    ws.Range("B9").Value = "Vertical step dz (ft)"
    ws.Range("B10").Value = "Tolerance on the water table, max |H - y| (ft)"
    ws.Range("B11").Value = "Max outer iterations"
    ws.Range("B12").Value = "Relaxation Omega for the water-table update (starting value)"
    ws.Range("B13").Value = "Use K by layer, table below (TRUE/FALSE)"
    ws.Range("B14").Value = "Write raster files for H and Psi (TRUE/FALSE)"
    ws.Range("B15").Value = "Raster folder (blank = this workbook's folder)"
    ws.Range("B16").Value = "Vertical exaggeration factor (flow net)"
    ws.Range("B17").Value = "Irrigation coefficient: ET rate to supply (in/day)"
    ws.Range("B18").Value = "Depth to bottom of layer below ground (ft)"
    ws.Range("C18").Value = "K (in/hr)"
    ws.Range("I2").Value = "Flow net drawing"
    ws.Range("I3").Value = "Number of equal head drops (equipotentials)"
    ws.Range("I4").Value = "Number of equal flow channels (streamlines)"
    ws.Range("I5").Value = "Show the full spacing, drain to drain (TRUE/FALSE)"
    ws.Range("I6").Value = "Redraw only: run DrawFlowNet with this sheet active"

    L = CDbl(ws.Range("C2").Value)
    DrainDepth = CDbl(ws.Range("C3").Value)
    ImpDepth = CDbl(ws.Range("C4").Value)
    WLDepth = CDbl(ws.Range("C5").Value)
    r0 = CDbl(ws.Range("C6").Value) / IN_PER_FT
    Ksingle = CDbl(ws.Range("C7").Value) * FTDAY_PER_INHR
    NxIn = CLng(ws.Range("C8").Value)
    dz = CDbl(ws.Range("C9").Value)
    Converge = CDbl(ws.Range("C10").Value)
    MaxOuter = CLng(ws.Range("C11").Value)
    Omega = CDbl(ws.Range("C12").Value)
    UseVarK = CBool(ws.Range("C13").Value)
    WriteRas = CBool(ws.Range("C14").Value)
    qET = CDbl(ws.Range("C17").Value) / IN_PER_FT            ' in/day -> ft/day

    D = ImpDepth - DrainDepth            ' drain level above the impermeable layer
    Ground = ImpDepth                    ' ground surface above the impermeable layer
    Hw = ImpDepth - WLDepth              ' water level above the impermeable layer

    Msg = ""
    If L <= 0 Then Msg = Msg & vbCrLf & "- the drain spacing L (C2) must be positive"
    If DrainDepth <= 0 Then Msg = Msg & vbCrLf & "- the drain depth (C3) must be positive"
    If ImpDepth <= DrainDepth Then Msg = Msg & vbCrLf & "- the impermeable layer (C4) must be deeper than the drain (C3)"
    If WLDepth < 0 Then Msg = Msg & vbCrLf & "- the water level (C5) cannot be above the ground surface"
    If r0 <= 0 Then Msg = Msg & vbCrLf & "- the drain radius (C6) must be positive"
    If r0 >= D And D > 0 Then Msg = Msg & vbCrLf & "- the drain radius (C6) must be smaller than the drain's height above the impermeable layer"
    If Hw <= D - r0 And r0 > 0 Then Msg = Msg & vbCrLf & "- the water level (C5) must be above the bottom of the drain (depth less than C3 + r0)"
    If (Not UseVarK) And Ksingle <= 0 Then Msg = Msg & vbCrLf & "- K (C7) must be positive"
    If NxIn < 5 Then Msg = Msg & vbCrLf & "- Nx (C8) must be at least 5"
    If dz <= 0 Then Msg = Msg & vbCrLf & "- dz (C9) must be positive"
    If Converge <= 0 Then Msg = Msg & vbCrLf & "- the tolerance (C10) must be positive"
    If MaxOuter < 1 Then Msg = Msg & vbCrLf & "- MaxOuter (C11) must be at least 1"
    If Omega <= 0 Then Msg = Msg & vbCrLf & "- Omega (C12) must be positive"
    If qET <= 0 Then Msg = Msg & vbCrLf & "- the irrigation coefficient (C17) must be positive"

    nLay = 0
    ReDim LayBot(1 To 1), LayK(1 To 1)
    If UseVarK Then
        Do
            v = ws.Cells(19 + nLay, 2).Value
            If IsEmpty(v) Then Exit Do
            If Not IsNumeric(v) Then Exit Do
            nLay = nLay + 1
            ReDim Preserve LayBot(1 To nLay), LayK(1 To nLay)
            LayBot(nLay) = CDbl(v)
            v = ws.Cells(18 + nLay, 3).Value
            If IsEmpty(v) Then
                Msg = Msg & vbCrLf & "- layer " & nLay & " (row " & (18 + nLay) & ") has no K"
            ElseIf Not IsNumeric(v) Then
                Msg = Msg & vbCrLf & "- layer " & nLay & " (row " & (18 + nLay) & ") has a K that is not a number"
            ElseIf CDbl(v) <= 0 Then
                Msg = Msg & vbCrLf & "- layer " & nLay & " (row " & (18 + nLay) & ") has K <= 0"
            Else
                LayK(nLay) = CDbl(v) * FTDAY_PER_INHR
            End If
            If nLay > 1 Then
                If LayBot(nLay) <= LayBot(nLay - 1) Then _
                    Msg = Msg & vbCrLf & "- layer depths must increase down the table (row " & (18 + nLay) & ")"
            End If
        Loop
        If nLay = 0 Then Msg = Msg & vbCrLf & "- C13 is TRUE but the layer table (B19 down) is empty"
    End If
    If Msg <> "" Then
        MsgBox "Please check the inputs on the Subirrigation sheet:" & Msg, vbExclamation
        Exit Sub
    End If

    S = L / 2
    Nz = Int(Hw / dz - 0.000000001) + 2   ' top row z >= Hw (the water table is never above the water level)

    '--- grid (refined toward the drain, as for drainage) ----------------------
    Nx = MakeXGrid(S, NxIn, dz, r0, x, dxMin)
    ReDim w(1 To Nx), z(1 To Nz)
    ReDim Y(1 To Nx), Ydup(1 To Nx), Resid(1 To Nx)
    ReDim H(1 To Nx, 1 To Nz), Phi(1 To Nx, 1 To Nz), Psi(1 To Nx, 1 To Nz)
    ReDim K(1 To Nx, 1 To Nz)
    ReDim Active(1 To Nx, 1 To Nz), IsDrain(1 To Nx, 1 To Nz), PsiOK(1 To Nx, 1 To Nz)
    ReDim FixedY(1 To Nx), JTop(1 To Nx)
    For j = 1 To Nz: z(j) = (j - 1) * dz: Next j
    For i = 1 To Nx
        If i = 1 Then
            w(i) = (x(2) - x(1)) / 2
        ElseIf i = Nx Then
            w(i) = (x(Nx) - x(Nx - 1)) / 2
        Else
            w(i) = (x(i + 1) - x(i - 1)) / 2
        End If
    Next i
    ' the drain: nodes within r0 of (S, D) at or below the water level.  The
    ' water table is held at the water level only over the drain opening at
    ' that level (when the drain is not fully submerged).
    If r0 * r0 - (Hw - D) ^ 2 > 0 Then HalfW = Sqr(r0 * r0 - (Hw - D) ^ 2) Else HalfW = 0
    nDrain = 0
    For i = 1 To Nx
        FixedY(i) = (HalfW > 0) And (S - x(i) <= HalfW + 0.000000000001)
        For j = 1 To Nz
            IsDrain(i, j) = ((x(i) - S) ^ 2 + (z(j) - D) ^ 2 <= r0 * r0 + 0.000000000001) And (z(j) <= Hw + 0.000000001)
            If IsDrain(i, j) Then nDrain = nDrain + 1
        Next j
    Next i
    If nDrain = 0 Then
        MsgBox "No grid node lies inside the drain below the water level: lower dz (C9) or raise the water level (C5).", vbExclamation
        Exit Sub
    End If

    '--- K ---------------------------------------------------------------------
    For i = 1 To Nx
        For j = 1 To Nz
            If UseVarK Then
                DepthBelow = Ground - z(j)
                K(i, j) = LayK(nLay)
                For iL = 1 To nLay
                    If DepthBelow <= LayBot(iL) + 0.000000001 Then K(i, j) = LayK(iL): Exit For
                Next iL
            Else
                K(i, j) = Ksingle
            End If
        Next j
    Next i
    Kmean = 0
    For i = 1 To Nx
        For j = 1 To Nz: Kmean = Kmean + K(i, j): Next j
    Next i
    Kmean = Kmean / (Nx * Nz)

    '--- first guess: Dupuit, h^2 = Hw^2 - (q/K)(S^2 - x^2), not below one cell --
    For i = 1 To Nx
        Ydup(i) = Hw * Hw - qET / Kmean * (S * S - x(i) * x(i))
        If Ydup(i) < dz * dz Then Ydup(i) = dz * dz
        Ydup(i) = Sqr(Ydup(i))
        If FixedY(i) Then Y(i) = Hw Else Y(i) = Ydup(i)
    Next i

    '--- outer loop: H = Hw - q * Phi on the trial water table; move it to H = z -
    SurfConverged = False: NoSupply = False
    OmegaEff = Omega: OmegaMin = Omega / 8: RPrev = -1
    HSolves = 0
    ReDim mHist(1 To MaxOuter)
    SurfStatus = "NOT converged in " & MaxOuter & " outer iterations"
    For it = 1 To MaxOuter
        OuterIt = it
        Application.StatusBar = "Subirrigation: outer iteration " & it
        HRes = SolvePhi(x, w, z, Y, K, IsDrain, Nx, Nz, dz, Phi, Active, JTop)
        HSolves = HSolves + 1
        Rmax = 0
        For i = 1 To Nx
            ' head on the water table: the top node's head plus the ET gradient
            ' carried up from the node to the surface
            Hsurf = Hw - qET * (Phi(i, JTop(i)) + (Y(i) - z(JTop(i))) / K(i, JTop(i)))
            If FixedY(i) Then Resid(i) = 0 Else Resid(i) = Hsurf - Y(i)
            If Abs(Resid(i)) > Rmax Then Rmax = Abs(Resid(i))
        Next i
        mHist(it) = Hw - Y(1)
        If Rmax <= Converge Then
            SurfConverged = True
            SurfStatus = "converged (max |H - y| on the water table <= tolerance)"
            Exit For
        End If
        If it >= 10 Then
            If Abs(mHist(it) - mHist(it - 5)) <= 0.0001 * Abs(mHist(it)) Then
                SurfConverged = True
                SurfStatus = "steady at grid-noise level (drawdown unchanged to 0.01%; max |H - y| = " & _
                             Format(Rmax, "0.0000") & " ft > tolerance)"
                Exit For
            End If
        End If
        If it > 1 And Rmax > RPrev And OmegaEff > OmegaMin * 1.0000001 Then OmegaEff = OmegaEff / 2
        RPrev = Rmax
        For i = 1 To Nx
            yNew = Y(i) + OmegaEff * Resid(i)
            If yNew > Hw Then yNew = Hw
            If yNew < dz Then yNew = dz
            If FixedY(i) Then yNew = Hw
            Y(i) = yNew
        Next i
    Next it
    ' the water table on the impermeable layer means no steady state: the
    ' drains cannot supply this ET at this spacing
    For i = 1 To Nx
        If Y(i) <= dz + 0.000000001 Then NoSupply = True
    Next i
    If NoSupply Then
        SurfConverged = False
        SurfStatus = "NO STEADY STATE: the drains cannot supply this ET at this spacing - the water table falls to the impermeable layer"
    End If
    mSteady = -1
    If OuterIt >= 6 Then
        If mHist(OuterIt) <> 0 Then mSteady = Abs(mHist(OuterIt) - mHist(OuterIt - 5)) / Abs(mHist(OuterIt)) * 100
    End If

    '--- final head field --------------------------------------------------------
    HRes = SolvePhi(x, w, z, Y, K, IsDrain, Nx, Nz, dz, Phi, Active, JTop) * qET
    HSolves = HSolves + 1
    For i = 1 To Nx
        For j = 1 To Nz
            If Active(i, j) Then H(i, j) = Hw - qET * Phi(i, j) Else H(i, j) = 0
        Next j
    Next i
    Rmax = 0
    For i = 1 To Nx
        If Not FixedY(i) Then
            Hsurf = H(i, JTop(i)) - qET * (Y(i) - z(JTop(i))) / K(i, JTop(i))
            If Abs(Hsurf - Y(i)) > Rmax Then Rmax = Abs(Hsurf - Y(i))
        End If
    Next i
    mNum = Hw - Y(1)

    '--- supply from the drain (should equal q * S) ------------------------------
    Supply = 0
    For i = 1 To Nx
        For j = 1 To Nz
            If IsDrain(i, j) And Active(i, j) Then
                If j = JTop(i) Then Supply = Supply + qET * w(i)      ' ET straight from the open water
                For nb = 1 To 4
                    Select Case nb
                        Case 1: i2 = i - 1: j2 = j
                        Case 2: i2 = i + 1: j2 = j
                        Case 3: i2 = i: j2 = j - 1
                        Case Else: i2 = i: j2 = j + 1
                    End Select
                    If i2 >= 1 And i2 <= Nx And j2 >= 1 And j2 <= Nz Then
                        If Active(i2, j2) And Not IsDrain(i2, j2) Then
                            Supply = Supply + FlowCond(i, j, i2, j2, x, w, z, Y, JTop, K, dz) * (Hw - H(i2, j2))
                        End If
                    End If
                Next nb
            End If
        Next j
    Next i

    '--- inverse Hooghoudt:  q L^2 = 8 Kb d m + 4 Ka m (2 hw - m), hw above the drain --
    Kb = 0: Ka = 0: nBelow = 0: nAbove = 0
    For i = 1 To Nx
        For j = 1 To Nz
            If Active(i, j) Then
                If z(j) <= D Then Kb = Kb + K(i, j): nBelow = nBelow + 1 Else Ka = Ka + K(i, j): nAbove = nAbove + 1
            End If
        Next j
    Next i
    If nBelow > 0 Then Kb = Kb / nBelow Else Kb = Kmean
    If nAbove > 0 Then Ka = Ka / nAbove Else Ka = Kmean
    de = EquivDepth(D, L, r0)
    xHoo = 2 * Application.WorksheetFunction.Pi() * D / L
    hwAbove = Hw - D
    mHoo = InvHooghoudtDrawdown(qET, L, Ka, Kb, de, hwAbove)
    mDup = InvHooghoudtDrawdown(qET, L, Ka, Kb, D, hwAbove)

    '--- stream function from the computed flows (negative: flow away from the drain)
    ReDim Fh(1 To Nx - 1, 1 To Nz), Pv(1 To Nx - 1, 1 To Nz)
    For i = 1 To Nx - 1
        acc = 0
        For j = 1 To Nz
            Fh(i, j) = 0
            If Active(i, j) And Active(i + 1, j) Then
                Fh(i, j) = FlowCond(i, j, i + 1, j, x, w, z, Y, JTop, K, dz) * (H(i, j) - H(i + 1, j))
            End If
            Pv(i, j) = acc + Fh(i, j) / 2
            acc = acc + Fh(i, j)
        Next j
    Next i
    PsiAbs = 0
    For i = 1 To Nx
        For j = 1 To Nz
            PsiOK(i, j) = Active(i, j) And Not IsDrain(i, j)
            Psi(i, j) = 0
            If PsiOK(i, j) Then
                If i > 1 And i < Nx Then
                    xl = (x(i - 1) + x(i)) / 2: xr = (x(i) + x(i + 1)) / 2
                    t = (x(i) - xl) / (xr - xl)
                    Psi(i, j) = (1 - t) * Pv(i - 1, j) + t * Pv(i, j)
                End If
                If Abs(Psi(i, j)) > PsiAbs Then PsiAbs = Abs(Psi(i, j))
            End If
        Next j
    Next i
    Application.StatusBar = "Writing results..."

    '--- results (I21:J44) --------------------------------------------------------
    ws.Range("J21:K44").ClearContents
    ws.Range("I20").Value = "Results"
    ws.Range("I21").Value = "Drain level above impermeable layer D = C4 - C3 (ft)"
    ws.Range("J21").Value = D
    ws.Range("I22").Value = "Water level at the drains: above impermeable layer / above drain level (ft)"
    ws.Range("J22").Value = Hw
    ws.Range("K22").Value = hwAbove
    ws.Range("I23").Value = "Drawdown midway between the drains, numerical (ft)"
    ws.Range("J23").Value = mNum
    ws.Range("I24").Value = "Water table midway: depth below ground (ft)"
    ws.Range("J24").Value = Ground - Y(1)
    ws.Range("I25").Value = "Water table midway: height above drain level (ft; negative = below)"
    ws.Range("J25").Value = Y(1) - D
    ws.Range("I26").Value = "Drawdown, inverse Hooghoudt (ft)"
    If mHoo >= 0 Then ws.Range("J26").Value = mHoo Else ws.Range("J26").Value = "no solution (ET too high for this spacing)"
    If mHoo > hwAbove Then ws.Range("K26").Value = "water table midway below drain level: outside the equation's assumptions"
    ws.Range("I27").Value = "Drawdown, Dupuit (inverse Hooghoudt with d = D) (ft)"
    If mDup >= 0 Then ws.Range("J27").Value = mDup Else ws.Range("J27").Value = "no solution"
    ws.Range("I28").Value = "Drawdown numerical / inverse Hooghoudt"
    If mHoo > 0 Then ws.Range("J28").Value = mNum / mHoo Else ws.Range("J28").Value = "n/a"
    ws.Range("I29").Value = "Equivalent depth de (ft)"
    ws.Range("J29").Value = de
    ws.Range("I30").Value = "Supply from the drain, half spacing (ft2/day per ft of drain)"
    ws.Range("J30").Value = Supply
    ws.Range("I31").Value = "Supply / (ET * S) (should be 1)"
    ws.Range("J31").Value = Supply / (qET * S)
    ws.Range("I32").Value = "Psi range, absolute (ft2/day)"
    ws.Range("J32").Value = PsiAbs
    ws.Range("I33").Value = "Grid: columns (refined) / smallest dx (ft)"
    ws.Range("J33").Value = Nx
    ws.Range("K33").Value = dxMin
    ws.Range("I34").Value = "K below drain Kb (in/hr)"
    ws.Range("J34").Value = Kb / FTDAY_PER_INHR
    ws.Range("I35").Value = "K above drain Ka (in/hr)"
    ws.Range("J35").Value = Ka / FTDAY_PER_INHR
    ws.Range("I36").Value = "Max residual of the head equations, final solve (ft)"
    ws.Range("J36").Value = HRes
    ws.Range("I37").Value = "Free surface"
    ws.Range("J37").Value = SurfStatus
    ws.Range("I38").Value = "Water table: max |H - y| on the final surface (ft)"
    ws.Range("J38").Value = Rmax
    ws.Range("I39").Value = "x = 2*pi*D/L (de formula: series if x > 0.5)"
    ws.Range("J39").Value = xHoo
    ws.Range("I40").Value = "K used"
    If UseVarK Then ws.Range("J40").Value = "by layer (" & nLay & " layers)" Else ws.Range("J40").Value = "single value (C7)"
    ws.Range("I41").Value = "Relaxation Omega actually used / outer iterations / head solves"
    ws.Range("J41").Value = OmegaEff
    ws.Range("K41").Value = OuterIt & " / " & HSolves
    ws.Range("I42").Value = "Nodes inside the drain (below the water level)"
    ws.Range("J42").Value = nDrain
    If nDrain < 3 Then ws.Range("K42").Value = "few: lower dz or raise r0 to resolve the drain"
    ws.Range("I43").Value = "Change in drawdown over the last 5 outer iterations (%)"
    If mSteady >= 0 Then ws.Range("J43").Value = mSteady Else ws.Range("J43").Value = "n/a (fewer than 6 iterations)"
    ws.Range("I44").Value = "Raster files"

    '--- water-table profile (E:G) -----------------------------------------------
    ws.Range("E1:G2000").ClearContents
    ws.Range("E1").Value = "x (ft)"
    ws.Range("F1").Value = "y, numerical (ft)"
    ws.Range("G1").Value = "y, Dupuit (ft)"
    ReDim arr(1 To Nx, 1 To 3)
    For i = 1 To Nx
        arr(i, 1) = x(i): arr(i, 2) = Y(i): arr(i, 3) = Ydup(i)
    Next i
    ws.Range("E2").Resize(Nx, 3).Value = arr

    '--- grids sheet ------------------------------------------------------------------
    Set wg = GetOrAddSheet(SHEET_SUBGRIDS, ws)
    wg.Cells.ClearContents
    rH = 1
    rPsi = rH + Nz + 4
    rK = rPsi + Nz + 4
    WriteGridBlock wg, rH, "Head H (ft) - rows z (ft above the impermeable layer), columns x (ft from the midpoint)", _
                   H, Active, x, z, Nx, Nz, 1#
    WriteGridBlock wg, rPsi, "Stream function Psi (ft2/day; negative = flow away from the drain) - blank inside the drain", _
                   Psi, PsiOK, x, z, Nx, Nz, 1#
    WriteGridBlock wg, rK, "Conductivity K (in/hr)", K, Active, x, z, Nx, Nz, 1# / FTDAY_PER_INHR
    wg.Cells(rK + Nz + 4, 1).Value = "Water table y (ft) at each column"
    ReDim arr(1 To 1, 1 To Nx)
    For i = 1 To Nx: arr(1, i) = Y(i): Next i
    wg.Cells(rK + Nz + 5, 2).Resize(1, Nx).Value = arr
    wg.Cells(rK + Nz + 5, 1).Value = "y"

    '--- raster files (Subirrigation_Head / _Psi) --------------------------------------
    If WriteRas Then
        RasDir = Trim$(CStr(ws.Range("C15").Value))
        If RasDir = "" Then RasDir = ThisWorkbook.Path
        If RasDir = "" Then
            RasNote = "not written: save the workbook first, or enter a folder in C15"
        ElseIf Not FolderExists(RasDir) Then
            RasNote = "not written: folder not found: " & RasDir
        Else
            If Right$(RasDir, 1) <> Application.PathSeparator Then RasDir = RasDir & Application.PathSeparator
            nR = CLng(S / dz + 0.5)
            If nR < 1 Then nR = 1
            dxr = S / nR
            ResampleToRaster H, Active, x, Y, z, Nx, Nz, nR, dxr, S, D, r0, Hw, True, FR, VR
            RasNote = WriteRaster(RasDir & "Subirrigation_Head", FR, VR, nR + 1, Nz, dxr, dz)
            If RasNote = "" Then
                ResampleToRaster Psi, PsiOK, x, Y, z, Nx, Nz, nR, dxr, S, D, r0, Hw, False, FR, VR
                RasNote = WriteRaster(RasDir & "Subirrigation_Psi", FR, VR, nR + 1, Nz, dxr, dz)
            End If
            If RasNote = "" Then RasNote = RasDir & "Subirrigation_Head.grd/.asc, Subirrigation_Psi.grd/.asc"
        End If
    Else
        RasNote = "not written (C14 = FALSE)"
    End If
    ws.Range("J44").Value = RasNote

    '--- charts ----------------------------------------------------------------------
    Application.StatusBar = "Drawing the flow net..."
    DrawFlowNetCore ws, SHEET_SUBGRIDS, SHEET_SUBDATA, True
    Application.StatusBar = False

    Msg = "Subirrigation solution: " & SurfStatus & vbCrLf & _
          "Drawdown midway (numerical) = " & Format(mNum, "0.000") & " ft" & vbCrLf
    If mHoo >= 0 Then
        Msg = Msg & "Drawdown (inverse Hooghoudt) = " & Format(mHoo, "0.000") & " ft" & vbCrLf
    Else
        Msg = Msg & "Inverse Hooghoudt: no solution (ET too high for this spacing)" & vbCrLf
    End If
    Msg = Msg & "Water table midway: " & Format(Ground - Y(1), "0.00") & " ft below ground" & vbCrLf & _
          "Supply / (ET * S) = " & Format(Supply / (qET * S), "0.0000")
    If Created Then Msg = "The Subirrigation sheet was created with the site inputs of the Flow net sheet; " & _
                          "check the water level (C5) and the ET rate (C17)." & vbCrLf & vbCrLf & Msg
    If NoSupply Then
        MsgBox Msg, vbExclamation
    Else
        MsgBox Msg, vbInformation
    End If
End Sub

' Smaller root of  q L^2 = 8 Kb d m + 4 Ka m (2 hw - m)  for the drawdown m
' (hw = water level above the drain, heights above drain level, as in the
' Drain spacing recalculator's inverse Hooghoudt).  -1 if there is no real
' root (the drains cannot supply q at this spacing).
Private Function InvHooghoudtDrawdown(ByVal q As Double, ByVal L As Double, ByVal Ka As Double, _
                                      ByVal Kb As Double, ByVal d As Double, ByVal hw As Double) As Double
    Dim a As Double, b As Double, c As Double, disc As Double
    a = 4 * Ka
    b = -(8 * Kb * d + 8 * Ka * hw)
    c = q * L * L
    If a = 0 Then
        If b = 0 Then InvHooghoudtDrawdown = -1 Else InvHooghoudtDrawdown = -c / b
        Exit Function
    End If
    disc = b * b - 4 * a * c
    If disc < 0 Then
        InvHooghoudtDrawdown = -1
    Else
        InvHooghoudtDrawdown = (-b - Sqr(disc)) / (2 * a)
    End If
End Function

' The Subirrigation sheet; created after Flow net on first use, with the site
' inputs (spacing, depths, drain, K, grid, layers, drawing) copied from Flow net.
Private Function GetSubSheet(ByRef Created As Boolean) As Worksheet
    Dim sh As Worksheet, src As Worksheet, k As Long
    Created = False
    On Error Resume Next
    Set sh = ThisWorkbook.Worksheets(SHEET_SUB)
    Set src = ThisWorkbook.Worksheets(SHEET_MAIN)
    On Error GoTo 0
    If Not sh Is Nothing Then
        Set GetSubSheet = sh
        Exit Function
    End If
    If src Is Nothing Then
        Set sh = ThisWorkbook.Worksheets.Add(After:=ThisWorkbook.Worksheets(ThisWorkbook.Worksheets.Count))
    Else
        Set sh = ThisWorkbook.Worksheets.Add(After:=src)
    End If
    sh.Name = SHEET_SUB
    Created = True
    If Not src Is Nothing Then
        sh.Range("C2:C4").Value = src.Range("C2:C4").Value
        sh.Range("C6:C16").Value = src.Range("C6:C16").Value
        sh.Range("J3:J5").Value = src.Range("J3:J5").Value
        k = 0
        Do While Not IsEmpty(src.Cells(19 + k, 2).Value) And k < 200
            k = k + 1
        Loop
        If k > 0 Then sh.Range("B19").Resize(k, 2).Value = src.Range("B19").Resize(k, 2).Value
        sh.Columns("A").ColumnWidth = src.Columns("A").ColumnWidth
        sh.Columns("B").ColumnWidth = src.Columns("B").ColumnWidth
        sh.Columns("I").ColumnWidth = src.Columns("I").ColumnWidth
        sh.Range("C11").Value = 60
    End If
    Set GetSubSheet = sh
End Function
'==============================================================================
' FLOW NET DRAWING
' Reads the last solution from the Grids sheet, traces equipotentials
' (contours of head) and streamlines (contours of the stream function) by
' marching squares on the solution grid, joins the pieces into polylines,
' writes them to the "Flow net data" sheet (gaps between polylines are
' blank rows) and draws them as an XY scatter chart on the Flow net sheet.
' The vertical exaggeration is applied through the chart's proportions:
' the plot area is sized so that one foot up is drawn Exag times longer
' than one foot across, and the axes stay in real feet.
'==============================================================================
Private Sub DrawFlowNetCore(ByVal ws As Worksheet, ByVal GridsName As String, ByVal DataName As String, _
                            ByVal IsSub As Boolean, Optional ByVal WaterLevel As Double = -1, _
                            Optional ByVal TitleText As String = "")
    ' WaterLevel >= 0: draw a held water level at the drains at that height
    ' (the transient days); TitleText replaces the chart title
    Dim wg As Worksheet, wd As Worksheet
    Dim co As ChartObject, ch As Chart, sr As Series
    Dim Nx As Long, Nz As Long, i As Long, j As Long, k As Long, nLev As Long
    Dim x() As Double, z() As Double, Hn() As Double, Pn() As Double, Yw() As Double
    Dim Hok() As Boolean, Pok() As Boolean
    Dim a As Variant, v As Variant
    Dim rPsi As Long, rK As Long, rY As Long
    Dim S As Double, D As Double, r0 As Double, Ground As Double, Exag As Double
    Dim nDrops As Long, nChan As Long, Full As Boolean, UseVarK As Boolean
    Dim hMin As Double, hMax As Double, pMax As Double, lev As Double, anyH As Boolean
    Dim tX As Double, tZ As Double, th As Double, zb As Double, xMin As Double, lX As Double, lZ As Double
    Dim eqX() As Variant, eqZ() As Variant, nEq As Long
    Dim stX() As Variant, stZ() As Variant, nSt As Long
    Dim wtX() As Variant, wtZ() As Variant, nWt As Long
    Dim drX() As Variant, drZ() As Variant, nDr As Long
    Dim bsX() As Variant, bsZ() As Variant, nBs As Long
    Dim gdX() As Variant, gdZ() As Variant, nGd As Long
    Dim lyX() As Variant, lyZ() As Variant, nLy As Long
    Dim lbX() As Variant, lbZ() As Variant, nLb As Long, lbT() As String
    Dim PW As Double, PH As Double, ratio As Double, MinGap As Double, LastX As Double
    Dim cX() As Double, cZ() As Double, cT() As String, nC As Long
    Dim ActualExag As Double
    Dim SolveName As String, pMin As Double, pExt As Double, Hw As Double
    Dim wlX() As Variant, wlZ() As Variant, nWl As Long, tick As Double
    Dim psX() As Variant, psZ() As Variant, nPs As Long, psT() As String, dPsi As Double
    Dim qX() As Double, qZ() As Double, qT() As String, nQ As Long, PsiFmt As String
    Dim nSeries As Long, nLabSer As Long

    On Error Resume Next
    Set wg = ThisWorkbook.Worksheets(GridsName)
    On Error GoTo 0
    If IsSub Then SolveName = "SolveSubirrigation" Else SolveName = "SolveFreeSurface"
    If GridsName = SHEET_TRGRIDS Then SolveName = "SolveTransient"
    If wg Is Nothing Then
        MsgBox "There is no solution to draw yet: run " & SolveName & " first.", vbExclamation
        Exit Sub
    End If

    '--- grid size and values -------------------------------------------------
    Nx = 0
    Do
        v = wg.Cells(2, 2 + Nx).Value
        If IsEmpty(v) Then Exit Do
        If Not IsNumeric(v) Then Exit Do
        Nx = Nx + 1
    Loop
    Nz = 0
    Do
        v = wg.Cells(3 + Nz, 1).Value
        If IsEmpty(v) Then Exit Do
        If Not IsNumeric(v) Then Exit Do
        Nz = Nz + 1
    Loop
    If Nx < 2 Or Nz < 2 Then
        MsgBox "The " & GridsName & " sheet does not hold a solution: run " & SolveName & " first.", vbExclamation
        Exit Sub
    End If
    rPsi = 1 + Nz + 4
    rK = rPsi + Nz + 4
    rY = rK + Nz + 5
    ReDim x(1 To Nx), z(1 To Nz), Hn(1 To Nx, 1 To Nz), Pn(1 To Nx, 1 To Nz), Yw(1 To Nx)
    ReDim Hok(1 To Nx, 1 To Nz), Pok(1 To Nx, 1 To Nz)
    a = wg.Cells(2, 2).Resize(1, Nx).Value
    For i = 1 To Nx: x(i) = CDbl(a(1, i)): Next i
    a = wg.Cells(3, 1).Resize(Nz, 1).Value
    For j = 1 To Nz: z(j) = CDbl(a(Nz - j + 1, 1)): Next j
    a = wg.Cells(3, 2).Resize(Nz, Nx).Value
    For j = 1 To Nz
        For i = 1 To Nx
            v = a(Nz - j + 1, i)
            Hok(i, j) = False
            If Not IsEmpty(v) Then
                If IsNumeric(v) Then Hok(i, j) = True: Hn(i, j) = CDbl(v)
            End If
        Next i
    Next j
    a = wg.Cells(rPsi + 2, 2).Resize(Nz, Nx).Value
    For j = 1 To Nz
        For i = 1 To Nx
            v = a(Nz - j + 1, i)
            Pok(i, j) = False
            If Not IsEmpty(v) Then
                If IsNumeric(v) Then Pok(i, j) = True: Pn(i, j) = CDbl(v)
            End If
        Next i
    Next j
    a = wg.Cells(rY, 2).Resize(1, Nx).Value
    For i = 1 To Nx: Yw(i) = CDbl(a(1, i)): Next i

    '--- drawing inputs ----------------------------------------------------------
    S = x(Nx)
    Ground = CDbl(ws.Range("C4").Value)
    D = Ground - CDbl(ws.Range("C3").Value)
    r0 = CDbl(ws.Range("C6").Value) / IN_PER_FT
    Exag = CDbl(ws.Range("C16").Value)
    If Exag <= 0 Then Exag = 1
    UseVarK = CBool(ws.Range("C13").Value)
    nDrops = CLng(ws.Range("J3").Value): If nDrops < 2 Then nDrops = 2
    nChan = CLng(ws.Range("J4").Value): If nChan < 2 Then nChan = 2
    Full = CBool(ws.Range("J5").Value)
    If Full Then xMin = -S Else xMin = 0
    ' plot area: 1 ft up drawn Exag times longer than 1 ft across
    ratio = (Ground * Exag) / (S - xMin)
    PW = 820: PH = PW * ratio
    If PH > 460 Then PH = 460: PW = PH / ratio
    If PW < 120 Then PW = 120
    MinGap = 30 * (S - xMin) / PW          ' about 30 points between head labels, in ft

    ReDim eqX(1 To 1024), eqZ(1 To 1024), stX(1 To 1024), stZ(1 To 1024)
    ReDim wtX(1 To 256), wtZ(1 To 256), drX(1 To 128), drZ(1 To 128)
    ReDim bsX(1 To 8), bsZ(1 To 8), gdX(1 To 8), gdZ(1 To 8), lyX(1 To 64), lyZ(1 To 64)
    ReDim lbX(1 To 64), lbZ(1 To 64), lbT(1 To 64)
    nEq = 0: nSt = 0: nWt = 0: nDr = 0: nBs = 0: nGd = 0: nLy = 0: nLb = 0

    '--- equipotentials: equal head drops between the drain and the midpoint ----
    anyH = False
    For i = 1 To Nx
        For j = 1 To Nz
            If Hok(i, j) Then
                If Not anyH Then
                    hMin = Hn(i, j): hMax = Hn(i, j): anyH = True
                Else
                    If Hn(i, j) < hMin Then hMin = Hn(i, j)
                    If Hn(i, j) > hMax Then hMax = Hn(i, j)
                End If
            End If
        Next j
    Next i
    ReDim cX(1 To nDrops), cZ(1 To nDrops), cT(1 To nDrops)
    nC = 0
    For k = 1 To nDrops - 1
        lev = hMin + k * (hMax - hMin) / nDrops
        ContourLevel Hn, Hok, x, z, Nx, Nz, lev, eqX, eqZ, nEq, tX, tZ, lX, lZ
        If tZ >= 0 Then
            nC = nC + 1
            cX(nC) = tX: cZ(nC) = tZ: cT(nC) = Format(lev, "0.00")
        End If
    Next k
    ' label each equipotential at its highest point, working from the
    ' midpoint toward the drain and skipping a label that would crowd the
    ' last one (the equipotentials bunch up near the drain)
    LastX = 1E+30
    For k = nC To 1 Step -1
        If Abs(cX(k) - LastX) >= MinGap Then
            nLb = nLb + 1
            If nLb > UBound(lbX) Then
                ReDim Preserve lbX(1 To 2 * UBound(lbX)): ReDim Preserve lbZ(1 To 2 * UBound(lbZ))
                ReDim Preserve lbT(1 To 2 * UBound(lbT))
            End If
            lbX(nLb) = cX(k): lbZ(nLb) = cZ(k): lbT(nLb) = cT(k)
            LastX = cX(k)
        End If
    Next k

    '--- streamlines: equal flow channels ----------------------------------------
    ' the stream function is positive for drainage (flow toward the drain) and
    ' negative for subirrigation (flow away from it): contour toward the
    ' extreme that is larger in size, and label sizes
    pMax = 0: pMin = 0
    For i = 1 To Nx
        For j = 1 To Nz
            If Pok(i, j) Then
                If Pn(i, j) > pMax Then pMax = Pn(i, j)
                If Pn(i, j) < pMin Then pMin = Pn(i, j)
            End If
        Next j
    Next i
    If Abs(pMin) > Abs(pMax) Then pExt = pMin Else pExt = pMax
    ReDim qX(1 To nChan), qZ(1 To nChan), qT(1 To nChan)
    ReDim psX(1 To 64), psZ(1 To 64), psT(1 To 64)
    nQ = 0: nPs = 0
    If pExt <> 0 Then
        dPsi = pExt / nChan
        ' enough decimals to tell neighbouring streamlines apart
        PsiFmt = "0.00"
        If Abs(dPsi) < 0.05 Then PsiFmt = "0.000"
        If Abs(dPsi) < 0.005 Then PsiFmt = "0.0000"
        For k = 1 To nChan - 1
            lev = k * dPsi
            ContourLevel Pn, Pok, x, z, Nx, Nz, lev, stX, stZ, nSt, tX, tZ, lX, lZ
            If lZ >= 0 Then
                nQ = nQ + 1
                qX(nQ) = lX: qZ(nQ) = lZ: qT(nQ) = Format(Abs(lev), PsiFmt)
            End If
        Next k
        ' label each streamline where it meets the water table (its point
        ' nearest the midpoint); on the left half when the full spacing is
        ' shown, so the labels do not collide with the head labels on the right
        LastX = 1E+30
        For k = 1 To nQ
            If Abs(qX(k) - LastX) >= MinGap Then
                nPs = nPs + 1
                If nPs > UBound(psX) Then
                    ReDim Preserve psX(1 To 2 * UBound(psX)): ReDim Preserve psZ(1 To 2 * UBound(psZ))
                    ReDim Preserve psT(1 To 2 * UBound(psT))
                End If
                If Full Then psX(nPs) = -qX(k) Else psX(nPs) = qX(k)
                psZ(nPs) = qZ(k): psT(nPs) = qT(k)
                LastX = qX(k)
            End If
        Next k
    End If
    If Full Then
        MirrorBuffer eqX, eqZ, nEq
        MirrorBuffer stX, stZ, nSt
    End If

    '--- water table, drains, base, ground surface, layer boundaries -------------
    If Full Then
        For i = Nx To 2 Step -1: PushPt wtX, wtZ, nWt, -x(i), Yw(i): Next i
    End If
    For i = 1 To Nx: PushPt wtX, wtZ, nWt, x(i), Yw(i): Next i
    For k = 0 To 48
        th = 2 * 3.14159265358979 * k / 48
        PushPt drX, drZ, nDr, S + r0 * Cos(th), D + r0 * Sin(th)
    Next k
    If Full Then
        PushPt drX, drZ, nDr, Empty, Empty
        For k = 0 To 48
            th = 2 * 3.14159265358979 * k / 48
            PushPt drX, drZ, nDr, -S + r0 * Cos(th), D + r0 * Sin(th)
        Next k
    End If
    ReDim wlX(1 To 16), wlZ(1 To 16)
    nWl = 0
    If IsSub Or WaterLevel >= 0 Then
        If IsSub Then Hw = Ground - CDbl(ws.Range("C5").Value) Else Hw = WaterLevel
        tick = 0.06 * (S - xMin)
        If tick < 4 * r0 Then tick = 4 * r0
        PushPt wlX, wlZ, nWl, S - tick, Hw
        PushPt wlX, wlZ, nWl, S, Hw
        If Full Then
            PushPt wlX, wlZ, nWl, Empty, Empty
            PushPt wlX, wlZ, nWl, -S, Hw
            PushPt wlX, wlZ, nWl, -S + tick, Hw
        End If
    End If
    PushPt bsX, bsZ, nBs, xMin, 0#
    PushPt bsX, bsZ, nBs, S, 0#
    PushPt gdX, gdZ, nGd, xMin, Ground
    PushPt gdX, gdZ, nGd, S, Ground
    If UseVarK Then
        k = 0
        Do
            v = ws.Cells(19 + k, 2).Value
            If IsEmpty(v) Then Exit Do
            If Not IsNumeric(v) Then Exit Do
            zb = Ground - CDbl(v)
            If zb > 0.000001 And zb < Ground - 0.000001 Then
                If nLy > 0 Then PushPt lyX, lyZ, nLy, Empty, Empty
                PushPt lyX, lyZ, nLy, xMin, zb
                PushPt lyX, lyZ, nLy, S, zb
            End If
            k = k + 1
        Loop
    End If

    '--- write the data ----------------------------------------------------------
    Set wd = GetOrAddSheet(DataName, ws)
    wd.Cells.ClearContents
    wd.Range("A1:V1").Value = Array("Equipotentials x (ft)", "z (ft)", "Streamlines x (ft)", "z (ft)", _
        "Water table x (ft)", "z (ft)", "Drain x (ft)", "z (ft)", "Impermeable layer x (ft)", "z (ft)", _
        "Ground surface x (ft)", "z (ft)", "Layer boundaries x (ft)", "z (ft)", "Head label x (ft)", "z (ft)", "Head (ft)", _
        "Psi label x (ft)", "z (ft)", "Psi (ft2/day)", "Water level x (ft)", "z (ft)")
    WriteBuffer wd, 1, eqX, eqZ, nEq
    WriteBuffer wd, 3, stX, stZ, nSt
    WriteBuffer wd, 5, wtX, wtZ, nWt
    WriteBuffer wd, 7, drX, drZ, nDr
    WriteBuffer wd, 9, bsX, bsZ, nBs
    WriteBuffer wd, 11, gdX, gdZ, nGd
    WriteBuffer wd, 13, lyX, lyZ, nLy
    WriteBuffer wd, 15, lbX, lbZ, nLb
    For k = 1 To nLb: wd.Cells(1 + k, 17).Value = lbT(k): Next k
    WriteBuffer wd, 18, psX, psZ, nPs
    WriteBuffer wd, 21, wlX, wlZ, nWl
    For k = 1 To nPs: wd.Cells(1 + k, 20).Value = psT(k): Next k

    '--- the chart ------------------------------------------------------------------
    On Error Resume Next
    ws.ChartObjects(CHART_NET).Delete
    On Error GoTo 0
    Set co = ws.ChartObjects.Add(ws.Range("L2").Left, ws.Range("L2").Top, PW + 110, PH + 135)
    co.Name = CHART_NET
    Set ch = co.Chart
    On Error Resume Next
    ch.ChartType = xlXYScatterLinesNoMarkers
    On Error GoTo 0
    Do While ch.SeriesCollection.Count > 0
        ch.SeriesCollection(1).Delete
    Loop
    nSeries = 0
    If nSt > 0 Then
        If IsSub Then
            AddXY ch, "Streamlines (labels: flow from the drain, ft2/day; " & Format(Abs(dPsi), PsiFmt) & _
                " per flow channel)", wd, 3, nSt, RGB(215, 48, 39), 1, msoLineSolid
        Else
            AddXY ch, "Streamlines (labels: stream function, ft2/day; " & Format(Abs(dPsi), PsiFmt) & _
                " per flow channel)", wd, 3, nSt, RGB(215, 48, 39), 1, msoLineSolid
        End If
        nSeries = nSeries + 1
    End If
    If nEq > 0 Then AddXY ch, "Equipotentials (labels: head, ft)", wd, 1, nEq, RGB(31, 120, 180), 1, msoLineDash: nSeries = nSeries + 1
    AddXY ch, "Water table", wd, 5, nWt, RGB(0, 0, 0), 1.75, msoLineSolid: nSeries = nSeries + 1
    AddXY ch, "Drain", wd, 7, nDr, RGB(64, 64, 64), 2.5, msoLineSolid: nSeries = nSeries + 1
    If nWl > 0 Then AddXY ch, "Water level held at the drains", wd, 21, nWl, RGB(0, 112, 192), 2.5, msoLineSolid: nSeries = nSeries + 1
    AddXY ch, "Impermeable layer", wd, 9, nBs, RGB(0, 0, 0), 2.5, msoLineSolid: nSeries = nSeries + 1
    AddXY ch, "Ground surface", wd, 11, nGd, RGB(140, 81, 10), 1.5, msoLineLongDash: nSeries = nSeries + 1
    If nLy > 0 Then AddXY ch, "Layer boundaries", wd, 13, nLy, RGB(150, 150, 150), 0.75, msoLineRoundDot: nSeries = nSeries + 1
    ' From here on the calls are formatting only: if Excel refuses one, skip
    ' it rather than stop (the lines are already on the chart).
    On Error Resume Next
    nLabSer = 0
    If nLb > 0 Then
        AddLabelSeries ch, "Head labels", wd, 15, nLb, lbT, RGB(31, 120, 180), xlLabelPositionAbove
        nSeries = nSeries + 1: nLabSer = nLabSer + 1
    End If
    If nPs > 0 Then
        If Full Then
            AddLabelSeries ch, "Stream function labels", wd, 18, nPs, psT, RGB(215, 48, 39), xlLabelPositionAbove
        Else
            AddLabelSeries ch, "Stream function labels", wd, 18, nPs, psT, RGB(215, 48, 39), xlLabelPositionBelow
        End If
        nSeries = nSeries + 1: nLabSer = nLabSer + 1
    End If
    ch.DisplayBlanksAs = xlNotPlotted
    ch.HasTitle = True
    If TitleText <> "" Then
        ch.ChartTitle.Text = TitleText
    ElseIf IsSub Then
        ch.ChartTitle.Text = "Subirrigation flow net: " & nDrops & " equal head drops, " & nChan & _
                             " equal flow channels (vertical exaggeration " & Exag & "x)"
    Else
        ch.ChartTitle.Text = "Flow net: " & nDrops & " equal head drops, " & nChan & _
                             " equal flow channels (vertical exaggeration " & Exag & "x)"
    End If
    ch.ChartTitle.Font.Size = 11
    ch.HasLegend = True
    ch.Legend.Position = xlLegendPositionBottom
    For k = 1 To nLabSer                         ' no legend entries for the label series (the last ones)
        ch.Legend.LegendEntries(ch.Legend.LegendEntries.Count).Delete
    Next k
    With ch.Axes(xlCategory)
        .MinimumScale = xMin
        .MaximumScale = S
        .MajorUnit = NiceStep(S - xMin, 8)
        .HasMajorGridlines = False
        .HasTitle = True
        .AxisTitle.Text = "x (ft), 0 = midway between the drains"
    End With
    With ch.Axes(xlValue)
        .MinimumScale = 0
        .MaximumScale = Ground
        .MajorUnit = NiceStep(Ground, 6)
        .HasMajorGridlines = False
        .HasTitle = True
        .AxisTitle.Text = "Height above impermeable layer (ft)"
    End With
    Err.Clear
    On Error GoTo 0
    SizePlotArea ch, PW, PH
    UpdateProfileChart ws, Nx, IsSub          ' the water-table chart, last (secondary)
    ' report the exaggeration actually drawn (Excel may round the plot area)
    On Error Resume Next
    ActualExag = (ch.PlotArea.InsideHeight / Ground) / (ch.PlotArea.InsideWidth / (S - xMin))
    If Err.Number = 0 And ActualExag > 0 Then
        ws.Range("D16").Value = "drawn at " & Format(ActualExag, "0.0") & "x"
    Else
        ws.Range("D16").Value = ""
    End If
    Err.Clear
    On Error GoTo 0
End Sub

' Sizes the plot area so its inside is PW x PH points.  Excel refuses any
' position or size that would put an edge of the plot area outside the
' chart area (run-time error -2147467259 "Method 'InsideLeft' of object
' 'PlotArea' failed"), so: let Excel lay the chart out, shrink the plot
' area, move it, then size it.  If Excel still refuses, size the outer
' plot area instead (the axis labels then take a little of the space).
Private Sub SizePlotArea(ByVal ch As Chart, ByVal PW As Double, ByVal PH As Double)
    Dim ok As Boolean
    DoEvents
    On Error Resume Next
    ch.Refresh
    Err.Clear
    With ch.PlotArea
        .InsideWidth = 40
        .InsideHeight = 40
        .InsideLeft = 65
        .InsideTop = 32
        .InsideWidth = PW
        .InsideHeight = PH
    End With
    ok = (Err.Number = 0)
    Err.Clear
    If Not ok Then
        With ch.PlotArea
            .Width = 60
            .Height = 60
            .Left = 8
            .Top = 26
            .Width = PW + 62
            .Height = PH + 40
        End With
        Err.Clear
    End If
    On Error GoTo 0
End Sub

' Adds a line series (XY scatter, no markers) from a column pair of the
' data sheet and returns it.
Private Function AddXY(ByVal ch As Chart, ByVal nm As String, ByVal wd As Worksheet, ByVal col As Long, _
                       ByVal n As Long, ByVal rgbCol As Long, ByVal wt As Single, ByVal dash As Long) As Series
    Dim sr As Series
    Set sr = ch.SeriesCollection.NewSeries
    sr.ChartType = xlXYScatterLinesNoMarkers
    sr.Name = nm
    sr.XValues = wd.Cells(2, col).Resize(n, 1)
    sr.Values = wd.Cells(2, col + 1).Resize(n, 1)
    On Error Resume Next                 ' formatting only
    sr.MarkerStyle = xlMarkerStyleNone
    With sr.Format.Line
        .Visible = msoTrue
        .ForeColor.RGB = rgbCol
        .Weight = wt
        .DashStyle = dash
    End With
    Err.Clear
    On Error GoTo 0
    Set AddXY = sr
End Function

' Adds a series of label points (no line, no markers) with one data label
' per point, from a column pair of the data sheet; the texts are given.
Private Sub AddLabelSeries(ByVal ch As Chart, ByVal nm As String, ByVal wd As Worksheet, ByVal col As Long, _
                           ByVal n As Long, ByRef texts() As String, ByVal rgbCol As Long, ByVal pos As Long)
    Dim sr As Series, k As Long
    Set sr = AddXY(ch, nm, wd, col, n, rgbCol, 0.75, msoLineSolid)
    On Error Resume Next                 ' formatting only
    sr.Format.Line.Visible = msoFalse
    sr.MarkerStyle = xlMarkerStyleNone
    For k = 1 To n
        With sr.Points(k)
            .HasDataLabel = True
            .DataLabel.Text = texts(k)
            .DataLabel.Position = pos
            .DataLabel.Font.Size = 8
            .DataLabel.Font.Color = rgbCol
        End With
    Next k
    Err.Clear
    On Error GoTo 0
End Sub

' A round axis step (1, 2 or 5 times a power of ten) giving about nTicks steps.
Private Function NiceStep(ByVal span As Double, ByVal nTicks As Long) As Double
    Dim raw As Double, mag As Double, f As Double
    If span <= 0 Then NiceStep = 1: Exit Function
    raw = span / nTicks
    mag = 10 ^ Int(Log(raw) / Log(10#))
    f = raw / mag
    If f <= 1 Then
        f = 1
    ElseIf f <= 2 Then
        f = 2
    ElseIf f <= 5 Then
        f = 5
    Else
        f = 10
    End If
    NiceStep = f * mag
End Function

' Appends a point (or, with Empty, a gap) to a growable buffer.
Private Sub PushPt(ByRef bx() As Variant, ByRef bz() As Variant, ByRef n As Long, _
                   ByVal xv As Variant, ByVal zv As Variant)
    n = n + 1
    If n > UBound(bx) Then
        ReDim Preserve bx(1 To 2 * UBound(bx))
        ReDim Preserve bz(1 To 2 * UBound(bz))
    End If
    bx(n) = xv: bz(n) = zv
End Sub

' Appends the mirror image (x -> -x) of everything in the buffer, after a gap.
' (The values are copied to plain variables first: passing an element of
' bx or bz itself to PushPt would lock the array, and PushPt's ReDim
' Preserve would then fail with run-time error 10.)
Private Sub MirrorBuffer(ByRef bx() As Variant, ByRef bz() As Variant, ByRef n As Long)
    Dim k As Long, n0 As Long, xv As Variant, zv As Variant
    n0 = n
    If n0 = 0 Then Exit Sub
    PushPt bx, bz, n, Empty, Empty
    For k = 1 To n0
        xv = bx(k): zv = bz(k)
        If IsEmpty(xv) Then
            PushPt bx, bz, n, Empty, Empty
        Else
            PushPt bx, bz, n, -xv, zv
        End If
    Next k
End Sub

' Writes a buffer to two columns of the data sheet from row 2 (gaps stay blank).
Private Sub WriteBuffer(ByVal wd As Worksheet, ByVal col As Long, ByRef bx() As Variant, _
                        ByRef bz() As Variant, ByVal n As Long)
    Dim k As Long, a() As Variant
    If n < 1 Then Exit Sub
    ReDim a(1 To n, 1 To 2)
    For k = 1 To n
        a(k, 1) = bx(k): a(k, 2) = bz(k)
    Next k
    wd.Cells(2, col).Resize(n, 2).Value = a
End Sub

'==============================================================================
' Contour of F = lev on the node grid (columns x(), rows z(); nodes valid
' where Ok), by marching squares.  A cell is used only if all four corners
' are valid.  Crossing points are interpolated linearly along the cell
' edges; ambiguous (saddle) cells are split using the cell-centre value.
' The segments are joined into polylines through their shared edges and
' appended to the buffer, each followed by a gap.  topX/topZ return the
' highest point on the contour (topZ = -1 if the level does not occur) and
' leftX/leftZ the point nearest the midpoint (smallest x) - for a streamline,
' where it meets the water table, since water moves toward the drain in
' drainage and away from it in subirrigation.
'==============================================================================
Private Sub ContourLevel(ByRef F() As Double, ByRef Ok() As Boolean, ByRef x() As Double, ByRef z() As Double, _
                         ByVal Nx As Long, ByVal Nz As Long, ByVal lev As Double, _
                         ByRef bx() As Variant, ByRef bz() As Variant, ByRef n As Long, _
                         ByRef topX As Double, ByRef topZ As Double, _
                         ByRef leftX As Double, ByRef leftZ As Double)
    Dim NH As Long, NE As Long, nSeg As Long, maxSeg As Long
    Dim ex() As Double, ez() As Double, segA() As Long, segB() As Long
    Dim eSeg1() As Long, eSeg2() As Long, used() As Boolean
    Dim i As Long, j As Long, sg As Long, e As Long, e2 As Long, nxt As Long, s0 As Long, guard As Long
    Dim fa As Double, fb As Double, fc As Double, fd As Double, ctr As Double
    Dim ba As Boolean, bb As Boolean, bc As Boolean, bd As Boolean, bctr As Boolean
    Dim eB As Long, eR As Long, eT As Long, eL As Long
    Dim cross(1 To 4) As Long, nc As Long

    topZ = -1: leftX = 1E+30: leftZ = -1
    NH = (Nx - 1) * Nz                       ' horizontal edges (i,j)-(i+1,j)
    NE = NH + Nx * (Nz - 1)                  ' plus vertical edges (i,j)-(i,j+1)
    maxSeg = 2 * (Nx - 1) * (Nz - 1) + 1
    ReDim ex(1 To NE), ez(1 To NE), eSeg1(1 To NE), eSeg2(1 To NE)
    ReDim segA(1 To maxSeg), segB(1 To maxSeg), used(1 To maxSeg)
    nSeg = 0
    For j = 1 To Nz - 1
        For i = 1 To Nx - 1
            If Ok(i, j) And Ok(i + 1, j) And Ok(i + 1, j + 1) And Ok(i, j + 1) Then
                fa = F(i, j): fb = F(i + 1, j): fc = F(i + 1, j + 1): fd = F(i, j + 1)
                ba = (fa >= lev): bb = (fb >= lev): bc = (fc >= lev): bd = (fd >= lev)
                eB = (j - 1) * (Nx - 1) + i
                eT = j * (Nx - 1) + i
                eL = NH + (j - 1) * Nx + i
                eR = NH + (j - 1) * Nx + i + 1
                nc = 0
                If ba <> bb Then
                    nc = nc + 1: cross(nc) = eB
                    EdgePoint ex, ez, eB, x(i), z(j), fa, x(i + 1), z(j), fb, lev
                End If
                If bb <> bc Then
                    nc = nc + 1: cross(nc) = eR
                    EdgePoint ex, ez, eR, x(i + 1), z(j), fb, x(i + 1), z(j + 1), fc, lev
                End If
                If bd <> bc Then
                    nc = nc + 1: cross(nc) = eT
                    EdgePoint ex, ez, eT, x(i), z(j + 1), fd, x(i + 1), z(j + 1), fc, lev
                End If
                If ba <> bd Then
                    nc = nc + 1: cross(nc) = eL
                    EdgePoint ex, ez, eL, x(i), z(j), fa, x(i), z(j + 1), fd, lev
                End If
                If nc = 2 Then
                    AddSeg segA, segB, eSeg1, eSeg2, nSeg, cross(1), cross(2)
                ElseIf nc = 4 Then
                    ctr = (fa + fb + fc + fd) / 4
                    bctr = (ctr >= lev)
                    ' cut off each corner that is on the other side from the centre
                    If ba <> bctr Then AddSeg segA, segB, eSeg1, eSeg2, nSeg, eB, eL
                    If bb <> bctr Then AddSeg segA, segB, eSeg1, eSeg2, nSeg, eB, eR
                    If bc <> bctr Then AddSeg segA, segB, eSeg1, eSeg2, nSeg, eR, eT
                    If bd <> bctr Then AddSeg segA, segB, eSeg1, eSeg2, nSeg, eT, eL
                End If
            End If
        Next i
    Next j

    ' join the segments into polylines
    For s0 = 1 To nSeg
        If Not used(s0) Then
            ' walk back from s0 to an open end (or once round a closed loop)
            sg = s0: e = segA(s0): guard = 0
            Do
                nxt = OtherSeg(eSeg1, eSeg2, e, sg)
                If nxt = 0 Or nxt = s0 Then Exit Do
                If used(nxt) Then Exit Do
                sg = nxt: e = OtherEdge(segA, segB, nxt, e)
                guard = guard + 1
                If guard > nSeg Then Exit Do
            Loop
            ' walk forward from there, emitting points
            PushPt bx, bz, n, ex(e), ez(e)
            If ez(e) > topZ Then topZ = ez(e): topX = ex(e)
            If ex(e) < leftX Then leftX = ex(e): leftZ = ez(e)
            guard = 0
            Do
                used(sg) = True
                e2 = OtherEdge(segA, segB, sg, e)
                PushPt bx, bz, n, ex(e2), ez(e2)
                If ez(e2) > topZ Then topZ = ez(e2): topX = ex(e2)
                If ex(e2) < leftX Then leftX = ex(e2): leftZ = ez(e2)
                nxt = OtherSeg(eSeg1, eSeg2, e2, sg)
                If nxt = 0 Then Exit Do
                If used(nxt) Then Exit Do
                sg = nxt: e = e2
                guard = guard + 1
                If guard > nSeg Then Exit Do
            Loop
            PushPt bx, bz, n, Empty, Empty
        End If
    Next s0
End Sub

Private Sub EdgePoint(ByRef ex() As Double, ByRef ez() As Double, ByVal e As Long, _
                      ByVal x1 As Double, ByVal z1 As Double, ByVal f1 As Double, _
                      ByVal x2 As Double, ByVal z2 As Double, ByVal f2 As Double, ByVal lev As Double)
    Dim t As Double
    If f2 = f1 Then t = 0.5 Else t = (lev - f1) / (f2 - f1)
    If t < 0 Then t = 0
    If t > 1 Then t = 1
    ex(e) = x1 + t * (x2 - x1)
    ez(e) = z1 + t * (z2 - z1)
End Sub

Private Sub AddSeg(ByRef segA() As Long, ByRef segB() As Long, ByRef eSeg1() As Long, ByRef eSeg2() As Long, _
                   ByRef nSeg As Long, ByVal e1 As Long, ByVal e2 As Long)
    nSeg = nSeg + 1
    segA(nSeg) = e1: segB(nSeg) = e2
    If eSeg1(e1) = 0 Then eSeg1(e1) = nSeg Else eSeg2(e1) = nSeg
    If eSeg1(e2) = 0 Then eSeg1(e2) = nSeg Else eSeg2(e2) = nSeg
End Sub

' The segment on edge e other than sg (0 if none).
Private Function OtherSeg(ByRef eSeg1() As Long, ByRef eSeg2() As Long, ByVal e As Long, ByVal sg As Long) As Long
    If eSeg1(e) = sg Then OtherSeg = eSeg2(e) Else OtherSeg = eSeg1(e)
End Function

' The edge of segment sg other than e.
Private Function OtherEdge(ByRef segA() As Long, ByRef segB() As Long, ByVal sg As Long, ByVal e As Long) As Long
    If segA(sg) = e Then OtherEdge = segB(sg) Else OtherEdge = segA(sg)
End Function
' Harmonic mean of two nodal K values - the face conductivity for flow
' in series between the two nodes.  Returns 0 if either K is 0.
Private Function KFace(ByVal K1 As Double, ByVal K2 As Double) As Double
    If K1 <= 0 Or K2 <= 0 Then
        KFace = 0
    Else
        KFace = 2 * K1 * K2 / (K1 + K2)
    End If
End Function

'==============================================================================
' Hooghoudt's equivalent depth, in the general form (Ritzema 1994):
'     de = pi*L / (8 * (ln(L/u) + F(x))),   x = 2*pi*D/L,   u = pi*r0
'     x <= 0.5:  F(x) = pi^2/(4x) + ln(x/(2*pi))
'     x >  0.5:  F(x) = sum over n = 1,3,5,... of 4*exp(-2nx) / (n*(1 - exp(-2nx)))
' The x <= 0.5 branch is algebraically the same as the short form
'     de = D / (1 + (8D/(pi*L)) * ln(D/u))
' used before; the series covers deep layers and close drain spacings,
' where the short form is no longer valid.  The two branches agree to
' about 1e-8 at x = 0.5.  de is capped at D.
'==============================================================================
Private Function EquivDepth(ByVal D As Double, ByVal L As Double, ByVal r0 As Double) As Double
    Const PI_ As Double = 3.14159265358979
    Dim xx As Double, u As Double, F As Double, t As Double, e As Double
    Dim n As Long
    u = PI_ * r0
    xx = 2 * PI_ * D / L
    If xx <= 0.5 Then
        F = PI_ * PI_ / (4 * xx) + Log(xx / (2 * PI_))
    Else
        F = 0
        For n = 1 To 199 Step 2
            e = Exp(-2 * n * xx)
            t = 4 * e / (n * (1 - e))
            F = F + t
            If t < 1E-12 Then Exit For
        Next n
    End If
    EquivDepth = PI_ * L / (8 * (Log(L / u) + F))
    If EquivDepth > D Then EquivDepth = D
End Function

' For a value v and an ascending array a(1..n): the two bracketing
' indices lo, hi and the fraction t (0 at a(lo), 1 at a(hi)).  Values
' outside the array are clamped to the end node (t = 0 at lo or t = 1 at hi).
' A value within 1e-9 ft of a node lands exactly on it.
Private Sub BracketIndex(ByRef a() As Double, ByVal n As Long, ByVal v As Double, _
                         ByRef lo As Long, ByRef hi As Long, ByRef t As Double)
    Dim kk As Long
    If n = 1 Then lo = 1: hi = 1: t = 0: Exit Sub
    If v <= a(1) + 0.000000001 Then lo = 1: hi = 2: t = 0: Exit Sub
    If v >= a(n) - 0.000000001 Then lo = n - 1: hi = n: t = 1: Exit Sub
    For kk = 1 To n - 1
        If v < a(kk + 1) Then Exit For
    Next kk
    lo = kk: hi = kk + 1
    If Abs(v - a(lo)) <= 0.000000001 Then
        t = 0
    ElseIf Abs(v - a(hi)) <= 0.000000001 Then
        t = 1
    Else
        t = (v - a(lo)) / (a(hi) - a(lo))
    End If
End Sub

'==============================================================================
' GRID AND FINITE VOLUMES
'==============================================================================
' Column positions from x = 0 (midpoint) to x = S (drain plane): spacing
' S/(NxIn-1) in the middle, shrinking by GROWTH per column toward the drain
' down to dxMin = min(dz, r0/3).  Returns the number of columns.
Private Function MakeXGrid(ByVal S As Double, ByVal NxIn As Long, ByVal dz As Double, ByVal r0 As Double, _
                           ByRef x() As Double, ByRef dxMin As Double) As Long
    Const GROWTH As Double = 1.2
    Dim dxMax As Double, d As Double, tot As Double, remLen As Double
    Dim nSp As Long, nU As Long, kk As Long, n As Long
    Dim sp() As Double
    dxMax = S / (NxIn - 1)
    dxMin = dz
    If r0 / 3 < dxMin Then dxMin = r0 / 3
    If dxMax < dxMin Then dxMin = dxMax
    ReDim sp(1 To 1000 + NxIn)
    nSp = 0: d = dxMin: tot = 0
    Do While d < dxMax And tot + d < S And nSp < 1000
        nSp = nSp + 1: sp(nSp) = d
        tot = tot + d: d = d * GROWTH
    Loop
    remLen = S - tot
    nU = -Int(-(remLen / dxMax - 0.000000001))      ' ceiling
    If nU < 1 Then nU = 1
    For kk = 1 To nU
        nSp = nSp + 1: sp(nSp) = remLen / nU
    Next kk
    n = nSp + 1
    ReDim x(1 To n)
    x(n) = S
    For kk = 1 To nSp
        x(n - kk) = x(n - kk + 1) - sp(kk)
    Next kk
    x(1) = 0
    MakeXGrid = n
End Function

' Bottom and top of the cell of node (i, j).  Interior cells are dz high;
' the bottom cell (z = 0) is dz/2; the top active cell of a column reaches
' up to the water table Y(i).
Private Function CellBot(ByVal j As Long, ByRef z() As Double, ByVal dz As Double) As Double
    If j = 1 Then CellBot = 0 Else CellBot = z(j) - dz / 2
End Function


Private Function CellTop(ByVal i As Long, ByVal j As Long, ByRef z() As Double, ByRef Y() As Double, _
                         ByRef JTop() As Long, ByVal dz As Double) As Double
    If j = JTop(i) Then
        CellTop = Y(i)
        If CellTop < z(j) Then CellTop = z(j)
    Else
        CellTop = z(j) + dz / 2
    End If
End Function

' Conductance (flow per unit head difference, per ft of drain) between
' two neighbouring active nodes: harmonic-mean K times the shared face
' (the overlap of the two cells' heights for a horizontal link, the cell
' width for a vertical one) over the distance between the nodes.
Private Function FlowCond(ByVal i As Long, ByVal j As Long, ByVal i2 As Long, ByVal j2 As Long, _
                          ByRef x() As Double, ByRef w() As Double, ByRef z() As Double, ByRef Y() As Double, _
                          ByRef JTop() As Long, ByRef K() As Double, ByVal dz As Double) As Double
    Dim t1 As Double, t2 As Double, hov As Double
    If j2 = j Then
        t1 = CellTop(i, j, z, Y, JTop, dz)
        t2 = CellTop(i2, j, z, Y, JTop, dz)
        If t2 < t1 Then t1 = t2
        hov = t1 - CellBot(j, z, dz)
        If hov < 0 Then hov = 0
        FlowCond = KFace(K(i, j), K(i2, j)) * hov / Abs(x(i2) - x(i))
    Else
        FlowCond = KFace(K(i, j), K(i, j2)) * w(i) / dz
    End If
End Function

' Assembles the head equations for UNIT recharge: Phi = (H - D)/q.
' Unit recharge per unit area enters the top cell of every column (w(i)),
' Phi = 0 on the drain nodes, no flow through the impermeable layer, the
' midpoint plane or the drain plane.  Dry nodes get identity rows.
Private Sub AssemblePhi(ByRef x() As Double, ByRef w() As Double, ByRef z() As Double, ByRef Y() As Double, _
                        ByRef K() As Double, ByRef IsDrain() As Boolean, ByRef Active() As Boolean, _
                        ByRef JTop() As Long, ByVal Nx As Long, ByVal Nz As Long, ByVal dz As Double, _
                        ByRef Ab() As Double, ByRef rhs() As Double, ByVal n As Long, ByVal bw As Long)
    Dim i As Long, j As Long, p As Long, nb As Long, i2 As Long, j2 As Long
    Dim c As Double, diag As Double
    ReDim Ab(1 To n, -bw To bw)
    ReDim rhs(1 To n)
    For j = 1 To Nz
        For i = 1 To Nx
            p = PIdx(i, j, Nx)
            If Not Active(i, j) Then
                Ab(p, 0) = 1: rhs(p) = 0
            ElseIf IsDrain(i, j) Then
                Ab(p, 0) = 1: rhs(p) = 0
            Else
                diag = 0
                For nb = 1 To 4
                    Select Case nb
                        Case 1: i2 = i - 1: j2 = j
                        Case 2: i2 = i + 1: j2 = j
                        Case 3: i2 = i: j2 = j - 1
                        Case Else: i2 = i: j2 = j + 1
                    End Select
                    If i2 >= 1 And i2 <= Nx And j2 >= 1 And j2 <= Nz Then   ' (separate If: VBA's And
                        If Active(i2, j2) Then                               '  does not short-circuit)
                            c = FlowCond(i, j, i2, j2, x, w, z, Y, JTop, K, dz)
                            diag = diag + c
                            AddLink Ab, rhs, p, PIdx(i2, j2, Nx), c, IsDrain(i2, j2), 0#
                        End If
                    End If
                Next nb
                If j = JTop(i) Then rhs(p) = rhs(p) + w(i)
                If diag > 0 Then
                    Ab(p, 0) = diag
                Else
                    Ab(p, 0) = 1: rhs(p) = 0         ' isolated node
                End If
            End If
        Next i
    Next j
End Sub

' Sets the active nodes and top node of each column for the water table
' Y, solves for Phi (head above drain level per unit recharge) exactly,
' and returns the largest residual of the equations.
Private Function SolvePhi(ByRef x() As Double, ByRef w() As Double, ByRef z() As Double, ByRef Y() As Double, _
                          ByRef K() As Double, ByRef IsDrain() As Boolean, ByVal Nx As Long, ByVal Nz As Long, _
                          ByVal dz As Double, ByRef Phi() As Double, ByRef Active() As Boolean, _
                          ByRef JTop() As Long) As Double
    Dim n As Long, bw As Long, i As Long, j As Long, p As Long
    Dim Ab() As Double, rhs() As Double, xs() As Double
    For i = 1 To Nx
        JTop(i) = 1
        For j = 1 To Nz
            Active(i, j) = (z(j) <= Y(i) + 0.000000001)
            If Active(i, j) Then JTop(i) = j
        Next j
        Active(i, 1) = True
    Next i
    n = Nx * Nz: bw = Nx
    AssemblePhi x, w, z, Y, K, IsDrain, Active, JTop, Nx, Nz, dz, Ab, rhs, n, bw
    BandSolve Ab, rhs, n, bw, xs
    For j = 1 To Nz
        For i = 1 To Nx
            If Active(i, j) Then Phi(i, j) = xs(PIdx(i, j, Nx)) Else Phi(i, j) = 0
        Next i
    Next j
    ' residual check: re-assemble and substitute the solution
    AssemblePhi x, w, z, Y, K, IsDrain, Active, JTop, Nx, Nz, dz, Ab, rhs, n, bw
    For j = 1 To Nz
        For i = 1 To Nx
            p = PIdx(i, j, Nx)
            xs(p) = Phi(i, j)
        Next i
    Next j
    SolvePhi = BandResidual(Ab, rhs, xs, n, bw)
End Function

'==============================================================================
' RASTER OUTPUT
'==============================================================================
' Resamples a node field F (valid where Valid is True) from the refined
' columns x() onto a uniform raster: nR+1 columns at spacing dxr from x = 0,
' the same rows z().  A raster node is wet if it is at or below the water
' table (interpolated); its value is interpolated linearly between the two
' columns either side, or taken from the one that is valid.
'   IsHead = True : a column that is dry at that height contributes its
'                   water-table elevation Y (on the water table H = z), so
'                   the head near the surface follows the water table
'                   smoothly instead of stepping from column to column.
'   IsHead = False: (stream function) raster nodes inside the drain (at or
'                   below WaterLevel: drain level for drainage, the held
'                   water level for subirrigation) are blank, and a dry
'                   column contributes nothing.
Private Sub ResampleToRaster(ByRef F() As Double, ByRef Valid() As Boolean, ByRef x() As Double, _
                             ByRef Y() As Double, ByRef z() As Double, ByVal Nx As Long, ByVal Nz As Long, _
                             ByVal nR As Long, ByVal dxr As Double, ByVal S As Double, ByVal D As Double, _
                             ByVal r0 As Double, ByVal WaterLevel As Double, ByVal IsHead As Boolean, _
                             ByRef FR() As Double, ByRef VR() As Boolean)
    Dim ir As Long, j As Long, lo As Long, hi As Long
    Dim xx As Double, t As Double, Yr As Double
    Dim fLo As Double, fHi As Double, vLo As Boolean, vHi As Boolean
    ReDim FR(1 To nR + 1, 1 To Nz), VR(1 To nR + 1, 1 To Nz)
    For ir = 1 To nR + 1
        xx = (ir - 1) * dxr
        If ir = nR + 1 Then xx = S
        BracketIndex x, Nx, xx, lo, hi, t
        Yr = (1 - t) * Y(lo) + t * Y(hi)
        For j = 1 To Nz
            VR(ir, j) = False: FR(ir, j) = 0
            If z(j) <= Yr + 0.000000001 Then
                vLo = Valid(lo, j): vHi = Valid(hi, j)
                If vLo Then fLo = F(lo, j)
                If vHi Then fHi = F(hi, j)
                If IsHead Then
                    If Not vLo Then fLo = Y(lo): vLo = True
                    If Not vHi Then fHi = Y(hi): vHi = True
                End If
                If (Not IsHead) And ((xx - S) ^ 2 + (z(j) - D) ^ 2 <= r0 * r0) And (z(j) <= WaterLevel + 0.000000001) Then
                    ' inside the drain: leave the stream function blank
                ElseIf vLo And vHi Then
                    FR(ir, j) = (1 - t) * fLo + t * fHi: VR(ir, j) = True
                ElseIf vLo Then
                    FR(ir, j) = fLo: VR(ir, j) = True
                ElseIf vHi Then
                    FR(ir, j) = fHi: VR(ir, j) = True
                End If
            End If
        Next j
    Next ir
End Sub

' Writes a uniform raster (ncols x nrows, spacing dxr across and dzr up,
' lower-left node at (0, 0)) as basePath & ".grd" (Surfer ASCII grid,
' bottom row first, blank = 1.70141E+38) and basePath & ".asc" (ESRI ASCII
' grid, top row first, NODATA = -9999; CELLSIZE when the cells are square,
' otherwise DX/DY).  Returns "" on success, otherwise a message.  Numbers
' are written with Str$, which always uses "." as the decimal point.
Private Function WriteRaster(ByVal basePath As String, ByRef FR() As Double, ByRef VR() As Boolean, _
                             ByVal ncols As Long, ByVal nrows As Long, _
                             ByVal dxr As Double, ByVal dzr As Double) As String
    Const GRD_BLANK As String = "1.70141E+38"
    Const ASC_NODATA As String = "-9999"
    Dim fn As Integer, i As Long, j As Long, rowText As String
    Dim vmin As Double, vmax As Double, anyWet As Boolean

    On Error GoTo Failed
    fn = 0
    anyWet = False
    For j = 1 To nrows
        For i = 1 To ncols
            If VR(i, j) Then
                If Not anyWet Then
                    vmin = FR(i, j): vmax = FR(i, j): anyWet = True
                Else
                    If FR(i, j) < vmin Then vmin = FR(i, j)
                    If FR(i, j) > vmax Then vmax = FR(i, j)
                End If
            End If
        Next i
    Next j
    If Not anyWet Then vmin = 0: vmax = 0

    fn = FreeFile
    Open basePath & ".grd" For Output As #fn
    Print #fn, "DSAA"
    Print #fn, NumText(ncols) & " " & NumText(nrows)
    Print #fn, NumText(0) & " " & NumText((ncols - 1) * dxr)
    Print #fn, NumText(0) & " " & NumText((nrows - 1) * dzr)
    Print #fn, NumText(vmin) & " " & NumText(vmax)
    For j = 1 To nrows
        rowText = ""
        For i = 1 To ncols
            If i > 1 Then rowText = rowText & " "
            If VR(i, j) Then rowText = rowText & NumText(FR(i, j)) Else rowText = rowText & GRD_BLANK
        Next i
        Print #fn, rowText
    Next j
    Close #fn
    fn = 0

    fn = FreeFile
    Open basePath & ".asc" For Output As #fn
    Print #fn, "ncols " & NumText(ncols)
    Print #fn, "nrows " & NumText(nrows)
    Print #fn, "xllcenter 0"
    Print #fn, "yllcenter 0"
    If Abs(dxr - dzr) <= 0.000000001 * dzr Then
        Print #fn, "cellsize " & NumText(dzr)
    Else
        Print #fn, "dx " & NumText(dxr)
        Print #fn, "dy " & NumText(dzr)
    End If
    Print #fn, "NODATA_value " & ASC_NODATA
    For j = nrows To 1 Step -1
        rowText = ""
        For i = 1 To ncols
            If i > 1 Then rowText = rowText & " "
            If VR(i, j) Then rowText = rowText & NumText(FR(i, j)) Else rowText = rowText & ASC_NODATA
        Next i
        Print #fn, rowText
    Next j
    Close #fn
    fn = 0
    WriteRaster = ""
    Exit Function

Failed:
    WriteRaster = "not written: " & Err.Description & " (" & basePath & ")"
    On Error Resume Next
    If fn <> 0 Then Close #fn
End Function

' A number as text with "." as the decimal point (Str$ ignores the
' regional settings; Format and CStr do not).
Private Function NumText(ByVal v As Double) As String
    NumText = Trim$(Str$(v))
End Function


Private Function FolderExists(ByVal folderPath As String) As Boolean
    On Error Resume Next
    FolderExists = (Len(Dir(folderPath, vbDirectory)) > 0)
    If Err.Number <> 0 Then FolderExists = False
    On Error GoTo 0
End Function

'==============================================================================
' DIRECT SOLVER
' Unknowns are numbered row by row,  p = (j - 1) * Nx + i,  for j = 1..Nz
' and i = 1..Nx, so a vertical neighbour is Nx away and the half-bandwidth
' is bw = Nx.  Every
' node gets an equation: dry nodes and fixed (Dirichlet) nodes get an
' identity row, and a fixed neighbour's value goes to the right-hand side.
' The matrix is stored by diagonals: Ab(p, off) is the coefficient of
' unknown p + off in equation p, off = -bw..bw.  It is a diagonally
' dominant M-matrix, so Gaussian elimination needs no pivoting and fill-in
' stays inside the band.  Work ~ n * bw^2: about 12 million multiply-adds
' for the default grid (61 refined columns, Nz = 91).
'==============================================================================
Private Function PIdx(ByVal i As Long, ByVal j As Long, ByVal Nx As Long) As Long
    PIdx = (j - 1) * Nx + i
End Function

' Adds the link from equation p to neighbour q (weight w): into the matrix
' if the neighbour is an unknown, into the right-hand side if it is fixed.
Private Sub AddLink(ByRef Ab() As Double, ByRef rhs() As Double, ByVal p As Long, ByVal q As Long, _
                    ByVal w As Double, ByVal NbrFixed As Boolean, ByVal NbrValue As Double)
    If NbrFixed Then
        rhs(p) = rhs(p) + w * NbrValue
    Else
        Ab(p, q - p) = Ab(p, q - p) - w
    End If
End Sub

' Banded Gaussian elimination without pivoting, then back substitution.
' Ab and rhs are overwritten; the solution is returned in xs(1..n).
Private Sub BandSolve(ByRef Ab() As Double, ByRef rhs() As Double, ByVal n As Long, _
                      ByVal bw As Long, ByRef xs() As Double)
    Dim kk As Long, r As Long, c As Long, last As Long
    Dim piv As Double, f As Double, s As Double
    For kk = 1 To n
        piv = Ab(kk, 0)
        last = kk + bw: If last > n Then last = n
        For r = kk + 1 To last
            f = Ab(r, kk - r)
            If f <> 0 Then
                f = f / piv
                For c = kk + 1 To last
                    Ab(r, c - r) = Ab(r, c - r) - f * Ab(kk, c - kk)
                Next c
                Ab(r, kk - r) = 0
                rhs(r) = rhs(r) - f * rhs(kk)
            End If
        Next r
    Next kk
    ReDim xs(1 To n)
    For kk = n To 1 Step -1
        last = kk + bw: If last > n Then last = n
        s = rhs(kk)
        For c = kk + 1 To last
            s = s - Ab(kk, c - kk) * xs(c)
        Next c
        xs(kk) = s / Ab(kk, 0)
    Next kk
End Sub

' Largest |row residual / diagonal| of Ab * xs = rhs (Ab and rhs as
' assembled, before elimination): the error of the solve in the units of
' the unknown.
Private Function BandResidual(ByRef Ab() As Double, ByRef rhs() As Double, ByRef xs() As Double, _
                              ByVal n As Long, ByVal bw As Long) As Double
    Dim p As Long, off As Long, r As Double, worst As Double
    worst = 0
    For p = 1 To n
        r = -rhs(p)
        For off = -bw To bw
            If p + off >= 1 And p + off <= n Then r = r + Ab(p, off) * xs(p + off)
        Next off
        If Ab(p, 0) <> 0 Then r = r / Ab(p, 0)
        If Abs(r) > worst Then worst = Abs(r)
    Next p
    BandResidual = worst
End Function
'==============================================================================
' TRANSIENT (daily rain and ET)
' The water table moves with the daily net recharge (rain - ET) and the flow
' to (or from) the drains.  Each time step dt, with Sy the drainable porosity:
'   top node of each column:  Sy*w/dt*(H - y_old) + sum C (H - Hn) = N*w
'   drain nodes (the drain disc at or below the drain water level): H = Hd
'   y_new = H at the top node
' i.e. implicit (stable for any step) with the geometry (wet cells, top cell
' heights) taken from the water table at the start of the step.  A step is
' halved while the water table would move more than the limit (C11), and
' lengthened again afterwards.  All the rain reaches the water table; water
' that would raise it above the ground runs off.  ET is taken from the water
' table: in full while it is within C12 of the ground, tapering to zero at
' C14.  A free drain (no level held that day) only takes water in: if it
' would supply water, the step is solved again without it.  A held level
' (controlled drainage / subirrigation) can drain or supply.
'==============================================================================
Public Sub SolveTransient()
    Dim ws As Worksheet, wx As Worksheet, wr As Worksheet, wp As Worksheet
    Dim L As Double, D As Double, r0 As Double, Ground As Double, Sy As Double
    Dim DrainDepth As Double, ImpDepth As Double, WT0 As Double, dYmax As Double
    Dim ETfull As Double, EText As Double, Ksingle As Double, dz As Double
    Dim Nx As Long, Nz As Long, NxIn As Long, dxMin As Double, S As Double
    Dim UseVarK As Boolean, nLay As Long, LayBot() As Double, LayK() As Double
    Dim DepthBelow As Double, iL As Long
    Dim nDays As Long, dRain() As Double, dET() As Double, dLev() As Double, dHeld() As Boolean
    Dim dDate() As Variant
    Dim x() As Double, w() As Double, z() As Double, Y() As Double, Ynew() As Double
    Dim K() As Double, H() As Double
    Dim Active() As Boolean, IsDrain() As Boolean, JTop() As Long
    Dim Nrate() As Double, ETr() As Double
    Dim i As Long, j As Long, dy As Long
    Dim Hd As Double, FreeDrain As Boolean, dt As Double, tLeft As Double, dMax As Double
    Dim qd As Double, ro As Double, dS As Double, yv As Double, Ym As Double
    Dim sN As Double, sEvap As Double, sDr As Double, sRo As Double, sDS As Double, nSteps As Long
    Dim cN As Double, cEvap As Double, cDr As Double, cSup As Double, cRo As Double, cDS As Double, cRain As Double
    Dim outD() As Variant, outY() As Variant, Msg As String, v As Variant
    Dim nSolves As Long, nTot As Long, SEW30 As Double, MinDepth As Double, MinDay As Long, Wet30 As Long
    Dim t0 As Double, ok As Boolean, Kb As Double

    t0 = Timer
    Set ws = GetTransSheet()
    TransDefaults ws

    L = CDbl(ws.Range("C2").Value)
    DrainDepth = CDbl(ws.Range("C3").Value)
    ImpDepth = CDbl(ws.Range("C4").Value)
    WT0 = CDbl(ws.Range("C5").Value)
    r0 = CDbl(ws.Range("C6").Value) / IN_PER_FT
    Ksingle = CDbl(ws.Range("C7").Value) * FTDAY_PER_INHR
    NxIn = CLng(ws.Range("C8").Value)
    dz = CDbl(ws.Range("C9").Value)
    Sy = CDbl(ws.Range("C10").Value)
    dYmax = CDbl(ws.Range("C11").Value)
    ETfull = CDbl(ws.Range("C12").Value)
    UseVarK = CBool(ws.Range("C13").Value)
    EText = CDbl(ws.Range("C14").Value)
    D = ImpDepth - DrainDepth
    Ground = ImpDepth

    Msg = ""
    If L <= 0 Then Msg = Msg & vbCrLf & "- the drain spacing L (C2) must be positive"
    If DrainDepth <= 0 Then Msg = Msg & vbCrLf & "- the drain depth (C3) must be positive"
    If ImpDepth <= DrainDepth Then Msg = Msg & vbCrLf & "- the impermeable layer (C4) must be deeper than the drain (C3)"
    If WT0 < 0 Or WT0 >= ImpDepth Then Msg = Msg & vbCrLf & "- the initial water table (C5) must be between the ground and the impermeable layer"
    If r0 <= 0 Then Msg = Msg & vbCrLf & "- the drain radius (C6) must be positive"
    If r0 >= D And D > 0 Then Msg = Msg & vbCrLf & "- the drain radius (C6) must be smaller than the drain's height above the impermeable layer"
    If (Not UseVarK) And Ksingle <= 0 Then Msg = Msg & vbCrLf & "- K (C7) must be positive"
    If NxIn < 5 Then Msg = Msg & vbCrLf & "- Nx (C8) must be at least 5"
    If dz <= 0 Then Msg = Msg & vbCrLf & "- dz (C9) must be positive"
    If Sy <= 0 Or Sy >= 1 Then Msg = Msg & vbCrLf & "- the drainable porosity (C10) must be between 0 and 1"
    If dYmax <= 0 Then Msg = Msg & vbCrLf & "- the step limit (C11) must be positive"
    If ETfull < 0 Or EText <= ETfull Then Msg = Msg & vbCrLf & "- the ET depths must satisfy 0 <= C12 < C14"
    ReadLayers ws, UseVarK, nLay, LayBot, LayK, Msg

    ' daily weather
    On Error Resume Next
    Set wx = ThisWorkbook.Worksheets(SHEET_WX)
    On Error GoTo 0
    If wx Is Nothing Then
        Msg = Msg & vbCrLf & "- there is no '" & SHEET_WX & "' sheet with the daily rain and ET"
    Else
        nDays = 0
        Do
            v = wx.Cells(2 + nDays, 2).Value
            If IsEmpty(v) Then Exit Do
            nDays = nDays + 1
        Loop
        If nDays = 0 Then Msg = Msg & vbCrLf & "- the '" & SHEET_WX & "' sheet has no rain in B2 down"
        If nDays > 0 Then
            ReDim dRain(1 To nDays), dET(1 To nDays), dLev(1 To nDays), dHeld(1 To nDays), dDate(1 To nDays)
            For dy = 1 To nDays
                dDate(dy) = wx.Cells(1 + dy, 1).Value
                v = wx.Cells(1 + dy, 2).Value
                If IsNumeric(v) Then dRain(dy) = CDbl(v) Else Msg = Msg & vbCrLf & "- rain on row " & (1 + dy) & " is not a number"
                v = wx.Cells(1 + dy, 3).Value
                If IsEmpty(v) Then
                    dET(dy) = 0
                ElseIf IsNumeric(v) Then
                    dET(dy) = CDbl(v)
                Else
                    Msg = Msg & vbCrLf & "- ET on row " & (1 + dy) & " is not a number"
                End If
                v = wx.Cells(1 + dy, 4).Value
                dHeld(dy) = False
                If Not IsEmpty(v) Then
                    If IsNumeric(v) Then
                        dHeld(dy) = True: dLev(dy) = CDbl(v)
                    ElseIf Trim$(CStr(v)) <> "" Then
                        Msg = Msg & vbCrLf & "- the water level on row " & (1 + dy) & " is not a number (leave it blank for free drainage)"
                    End If
                End If
                If Len(Msg) > 2000 Then Exit For
            Next dy
        End If
    End If
    If Msg <> "" Then
        MsgBox "Please check the inputs:" & Msg, vbExclamation
        Exit Sub
    End If

    '--- grid: as for drainage, rows up to the ground surface -----------------
    S = L / 2
    Nz = Int(Ground / dz - 0.000000001) + 2
    Nx = MakeXGrid(S, NxIn, dz, r0, x, dxMin)
    ReDim w(1 To Nx), z(1 To Nz), Y(1 To Nx), Ynew(1 To Nx), Nrate(1 To Nx), ETr(1 To Nx)
    ReDim K(1 To Nx, 1 To Nz), H(1 To Nx, 1 To Nz)
    ReDim Active(1 To Nx, 1 To Nz), IsDrain(1 To Nx, 1 To Nz), JTop(1 To Nx)
    For j = 1 To Nz: z(j) = (j - 1) * dz: Next j
    For i = 1 To Nx
        If i = 1 Then
            w(i) = (x(2) - x(1)) / 2
        ElseIf i = Nx Then
            w(i) = (x(Nx) - x(Nx - 1)) / 2
        Else
            w(i) = (x(i + 1) - x(i - 1)) / 2
        End If
    Next i
    For i = 1 To Nx
        For j = 1 To Nz
            If UseVarK Then
                DepthBelow = Ground - z(j)
                K(i, j) = LayK(nLay)
                For iL = 1 To nLay
                    If DepthBelow <= LayBot(iL) + 0.000000001 Then K(i, j) = LayK(iL): Exit For
                Next iL
            Else
                K(i, j) = Ksingle
            End If
        Next j
    Next i
    ' initial water table: the Dupuit ellipse from drain level at the drain to
    ' C5 midway, or flat when C5 is below drain level
    Ym = Ground - WT0
    For i = 1 To Nx
        If Ym > D Then
            Y(i) = Sqr(D * D + (Ym * Ym - D * D) * (1 - (x(i) / S) ^ 2))
        Else
            Y(i) = Ym
        End If
    Next i

    ReDim outD(1 To nDays, 1 To 12), outY(1 To nDays + 1, 1 To Nx + 1)
    outY(1, 1) = 0
    For i = 1 To Nx: outY(1, i + 1) = Y(i): Next i
    nSolves = 0: nTot = 0
    cN = 0: cEvap = 0: cDr = 0: cSup = 0: cRo = 0: cDS = 0: cRain = 0
    SEW30 = 0: MinDepth = 1E+30: MinDay = 0: Wet30 = 0

    '--- day by day ---------------------------------------------------------------
    For dy = 1 To nDays
        If dy Mod 5 = 1 Or dy = nDays Then
            Application.StatusBar = "Transient: day " & dy & " of " & nDays & " (" & Format(Timer - t0, "0") & " s)"
            DoEvents
        End If
        If dHeld(dy) Then
            Hd = Ground - dLev(dy)
            If Hd < D Then Hd = D
            FreeDrain = False
        Else
            Hd = D
            FreeDrain = True
        End If
        sN = 0: sEvap = 0: sDr = 0: sRo = 0: sDS = 0: nSteps = 0
        tLeft = 1: dt = 1
        Do While tLeft > 0.000000000001
            If dt > tLeft Then dt = tLeft
            SetGeom z, Y, Nx, Nz, Active, JTop
            For i = 1 To Nx
                ETr(i) = dET(dy) / IN_PER_FT * ETFactor(Ground - Y(i), ETfull, EText)
                Nrate(i) = dRain(dy) / IN_PER_FT - ETr(i)
            Next i
            SetDrain x, z, S, D, r0, Hd, Nx, Nz, IsDrain, True
            SolveTransStep x, w, z, Y, K, IsDrain, Active, JTop, Nx, Nz, dz, Hd, Sy, dt, Nrate, False, H
            nSolves = nSolves + 1
            qd = TransDrainFlux(x, w, z, Y, K, IsDrain, Active, JTop, Nx, Nz, dz, Hd, H, Nrate)
            If FreeDrain And qd < 0 Then
                ' a free drain only takes water in
                SetDrain x, z, S, D, r0, Hd, Nx, Nz, IsDrain, False
                SolveTransStep x, w, z, Y, K, IsDrain, Active, JTop, Nx, Nz, dz, Hd, Sy, dt, Nrate, False, H
                nSolves = nSolves + 1
                qd = 0
            End If
            dMax = 0
            For i = 1 To Nx
                If IsDrain(i, JTop(i)) Then Ynew(i) = Hd Else Ynew(i) = H(i, JTop(i))
                yv = Ynew(i)
                If yv > Ground Then yv = Ground
                If Abs(yv - Y(i)) > dMax Then dMax = Abs(yv - Y(i))
            Next i
            If dMax > dYmax And dt > 1# / 256 Then
                dt = dt / 2                       ' too big a move: try again with half the step
            Else
                ro = 0: dS = 0
                For i = 1 To Nx
                    If Ynew(i) > Ground Then ro = ro + Sy * w(i) * (Ynew(i) - Ground): Ynew(i) = Ground
                    If Ynew(i) < dz Then Ynew(i) = dz
                    If Not IsDrain(i, JTop(i)) Then dS = dS + Sy * w(i) * (Ynew(i) - Y(i))
                    sN = sN + Nrate(i) * w(i) * dt
                    sEvap = sEvap + ETr(i) * w(i) * dt
                Next i
                sDr = sDr + qd * dt: sRo = sRo + ro: sDS = sDS + dS
                nSteps = nSteps + 1
                For i = 1 To Nx: Y(i) = Ynew(i): Next i
                tLeft = tLeft - dt
                dt = 2 * dt
                If dt > 1 Then dt = 1
            End If
        Loop
        nTot = nTot + nSteps
        ' daily results, in inches over the field (per unit area: / S)
        outD(dy, 1) = dy
        outD(dy, 2) = dDate(dy)
        outD(dy, 3) = dRain(dy)
        outD(dy, 4) = sEvap / S * IN_PER_FT
        outD(dy, 5) = sDr / S * IN_PER_FT
        outD(dy, 6) = sRo / S * IN_PER_FT
        outD(dy, 7) = Ground - Y(1)
        If dHeld(dy) Then outD(dy, 8) = Ground - Hd Else outD(dy, 8) = "free"
        outD(dy, 9) = nSteps
        outD(dy, 10) = (sN - sDr - sRo - sDS) / S * IN_PER_FT
        cRain = cRain + dRain(dy): cN = cN + sN: cEvap = cEvap + sEvap: cRo = cRo + sRo: cDS = cDS + sDS
        If sDr >= 0 Then cDr = cDr + sDr Else cSup = cSup - sDr
        ' wetness: SEW30 (cm-days of water table above 30 cm, midway)
        If (Ground - Y(1)) * 30.48 < 30 Then SEW30 = SEW30 + (30 - (Ground - Y(1)) * 30.48): Wet30 = Wet30 + 1
        If Ground - Y(1) < MinDepth Then MinDepth = Ground - Y(1): MinDay = dy
        outY(dy + 1, 1) = dy
        For i = 1 To Nx: outY(dy + 1, i + 1) = Y(i): Next i
    Next dy
    Application.StatusBar = "Writing results..."

    '--- daily results sheet -------------------------------------------------------
    Set wr = GetOrAddSheet(SHEET_TRRES, ws)
    wr.Cells.ClearContents
    wr.Range("A1:L1").Value = Array("Day", "Date", "Rain (in)", "ET from the water table (in)", _
        "Drain flow (in; negative = supplied by the drain)", "Runoff (in)", "Water table midway, depth below ground (ft)", _
        "Water level at the drains (ft below ground, or free)", "Time steps", "Water balance error (in)", _
        "Selected day: water table", "Selected day: drain flow")
    wr.Range("A2").Resize(nDays, 10).Value = outD
    ' markers for the selected day (J7 on the Transient sheet), as formulas so that
    ' they follow the day slider without a macro
    wr.Range("K2").Resize(nDays, 1).FormulaR1C1 = "=IF(RC1='" & SHEET_TR & "'!R7C10,RC7,NA())"
    wr.Range("L2").Resize(nDays, 1).FormulaR1C1 = "=IF(RC1='" & SHEET_TR & "'!R7C10,RC5,NA())"

    Set wp = GetOrAddSheet(SHEET_TRPROF, ws)
    wp.Cells.ClearContents
    wp.Cells(1, 1).Value = "Day \ x (ft)"
    For i = 1 To Nx: wp.Cells(1, i + 1).Value = x(i): Next i
    wp.Range("A2").Resize(nDays + 1, Nx + 1).Value = outY
    wp.Cells(nDays + 3, 1).Value = "Water table height above the impermeable layer (ft) at the end of each day; day 0 = start"

    '--- summary (I21:J35) -----------------------------------------------------------
    ws.Range("J21:K36").ClearContents
    ws.Range("I20").Value = "Results for the period (inches over the field)"
    ws.Range("I21").Value = "Drain level above impermeable layer D = C4 - C3 (ft)"
    ws.Range("J21").Value = D
    ws.Range("I22").Value = "Days"
    ws.Range("J22").Value = nDays
    ws.Range("I23").Value = "Rain (in)"
    ws.Range("J23").Value = cRain
    ws.Range("I24").Value = "ET taken from the water table (in)"
    ws.Range("J24").Value = cEvap / S * IN_PER_FT
    ws.Range("I25").Value = "Drain outflow (in)"
    ws.Range("J25").Value = cDr / S * IN_PER_FT
    ws.Range("I26").Value = "Water supplied by the drains (held level) (in)"
    ws.Range("J26").Value = cSup / S * IN_PER_FT
    ws.Range("I27").Value = "Surface runoff (in)"
    ws.Range("J27").Value = cRo / S * IN_PER_FT
    ws.Range("I28").Value = "Change in storage (in)"
    ws.Range("J28").Value = cDS / S * IN_PER_FT
    ws.Range("I29").Value = "Water balance error (in)"
    ws.Range("J29").Value = (cN - (cDr - cSup) - cRo - cDS) / S * IN_PER_FT
    ws.Range("I30").Value = "SEW30, midway (cm-days of water table within 30 cm of the ground)"
    ws.Range("J30").Value = SEW30
    ws.Range("I31").Value = "Days with the water table within 30 cm of the ground, midway"
    ws.Range("J31").Value = Wet30
    ws.Range("I32").Value = "Shallowest water table midway (ft below ground) / on day"
    ws.Range("J32").Value = MinDepth
    ws.Range("K32").Value = MinDay
    ws.Range("I33").Value = "Grid: columns (refined) x rows / smallest dx (ft)"
    ws.Range("J33").Value = Nx & " x " & Nz
    ws.Range("K33").Value = dxMin
    ws.Range("I34").Value = "Time steps / head solves"
    ws.Range("J34").Value = nTot
    ws.Range("K34").Value = nSolves
    ws.Range("I35").Value = "Run time (s)"
    ws.Range("J35").Value = Timer - t0

    '--- charts, day slider and the flow net for the selected day -----------------
    TransTimeCharts ws, wr, nDays
    TransSlider ws, nDays
    If CLng(Val(ws.Range("J7").Value)) < 1 Or CLng(Val(ws.Range("J7").Value)) > nDays Then ws.Range("J7").Value = MinDay
    Application.StatusBar = False
    ShowDay
    MsgBox "Transient run finished: " & nDays & " days in " & Format(Timer - t0, "0") & " s." & vbCrLf & _
           "Drain outflow " & Format(cDr / S * IN_PER_FT, "0.00") & " in, runoff " & Format(cRo / S * IN_PER_FT, "0.00") & _
           " in, SEW30 " & Format(SEW30, "0") & " cm-days." & vbCrLf & _
           "Use the day slider (or type a day in J7 and run ShowDay) to see the water table and flow net on any day.", vbInformation
End Sub

' Shows the water table and flow net on the day in J7 of the Transient sheet,
' from the last SolveTransient run: the flow field for that day's water table
' (head = elevation on the water table) and drain level.
Public Sub ShowDay()
    Dim ws As Worksheet, wp As Worksheet, wg As Worksheet, wx As Worksheet
    Dim L As Double, D As Double, r0 As Double, Ground As Double, dz As Double
    Dim DrainDepth As Double, ImpDepth As Double, Ksingle As Double
    Dim Nx As Long, Nz As Long, NxIn As Long, dxMin As Double, S As Double, nDays As Long
    Dim UseVarK As Boolean, nLay As Long, LayBot() As Double, LayK() As Double
    Dim DepthBelow As Double, iL As Long
    Dim x() As Double, w() As Double, z() As Double, Y() As Double, Y0() As Double
    Dim K() As Double, H() As Double, Psi() As Double, Pv() As Double, Fh() As Double
    Dim Active() As Boolean, IsDrain() As Boolean, PsiOK() As Boolean, JTop() As Long
    Dim Nrate() As Double
    Dim i As Long, j As Long, dy As Long, rK As Long, rPsi As Long
    Dim Hd As Double, Held As Boolean, qd As Double, acc As Double, xl As Double, xr As Double, t As Double
    Dim v As Variant, a As Variant, Msg As String, Title As String, DateTxt As String, arr() As Variant

    Set ws = GetTransSheet()
    On Error Resume Next
    Set wp = ThisWorkbook.Worksheets(SHEET_TRPROF)
    Set wx = ThisWorkbook.Worksheets(SHEET_WX)
    On Error GoTo 0
    If wp Is Nothing Then
        MsgBox "There is no transient run to show yet: run SolveTransient first.", vbExclamation
        Exit Sub
    End If
    nDays = 0
    Do
        v = wp.Cells(3 + nDays, 1).Value
        If IsEmpty(v) Then Exit Do
        If Not IsNumeric(v) Then Exit Do
        nDays = nDays + 1
    Loop
    If nDays < 1 Then
        MsgBox "The '" & SHEET_TRPROF & "' sheet holds no days: run SolveTransient first.", vbExclamation
        Exit Sub
    End If
    dy = CLng(Val(ws.Range("J7").Value))
    If dy < 1 Then dy = 1
    If dy > nDays Then dy = nDays
    ws.Range("J7").Value = dy

    L = CDbl(ws.Range("C2").Value)
    DrainDepth = CDbl(ws.Range("C3").Value)
    ImpDepth = CDbl(ws.Range("C4").Value)
    r0 = CDbl(ws.Range("C6").Value) / IN_PER_FT
    Ksingle = CDbl(ws.Range("C7").Value) * FTDAY_PER_INHR
    NxIn = CLng(ws.Range("C8").Value)
    dz = CDbl(ws.Range("C9").Value)
    UseVarK = CBool(ws.Range("C13").Value)
    D = ImpDepth - DrainDepth
    Ground = ImpDepth
    S = L / 2
    Msg = ""
    ReadLayers ws, UseVarK, nLay, LayBot, LayK, Msg
    If Msg <> "" Then
        MsgBox "Please check the inputs:" & Msg, vbExclamation
        Exit Sub
    End If
    Nz = Int(Ground / dz - 0.000000001) + 2
    Nx = MakeXGrid(S, NxIn, dz, r0, x, dxMin)
    ' the stored run must be for this grid
    i = 0
    Do
        v = wp.Cells(1, 2 + i).Value
        If IsEmpty(v) Then Exit Do
        i = i + 1
    Loop
    If i <> Nx Then
        MsgBox "The inputs have changed since the last run (the grid no longer matches): run SolveTransient again.", vbExclamation
        Exit Sub
    End If
    ReDim w(1 To Nx), z(1 To Nz), Y(1 To Nx), Y0(1 To Nx), Nrate(1 To Nx)
    ReDim K(1 To Nx, 1 To Nz), H(1 To Nx, 1 To Nz), Psi(1 To Nx, 1 To Nz)
    ReDim Active(1 To Nx, 1 To Nz), IsDrain(1 To Nx, 1 To Nz), PsiOK(1 To Nx, 1 To Nz), JTop(1 To Nx)
    For j = 1 To Nz: z(j) = (j - 1) * dz: Next j
    For i = 1 To Nx
        If i = 1 Then
            w(i) = (x(2) - x(1)) / 2
        ElseIf i = Nx Then
            w(i) = (x(Nx) - x(Nx - 1)) / 2
        Else
            w(i) = (x(i + 1) - x(i - 1)) / 2
        End If
        For j = 1 To Nz
            If UseVarK Then
                DepthBelow = Ground - z(j)
                K(i, j) = LayK(nLay)
                For iL = 1 To nLay
                    If DepthBelow <= LayBot(iL) + 0.000000001 Then K(i, j) = LayK(iL): Exit For
                Next iL
            Else
                K(i, j) = Ksingle
            End If
        Next j
    Next i
    a = wp.Cells(2 + dy, 2).Resize(1, Nx).Value
    For i = 1 To Nx: Y(i) = CDbl(a(1, i)): Next i
    a = wp.Cells(2, 2).Resize(1, Nx).Value
    For i = 1 To Nx: Y0(i) = CDbl(a(1, i)): Next i

    ' that day's drain level
    Held = False: Hd = D: DateTxt = ""
    If Not wx Is Nothing Then
        v = wx.Cells(1 + dy, 4).Value
        If Not IsEmpty(v) Then
            If IsNumeric(v) Then
                Held = True
                Hd = Ground - CDbl(v)
                If Hd < D Then Hd = D
            End If
        End If
        v = wx.Cells(1 + dy, 1).Value
        If IsDate(v) Then DateTxt = " (" & Format(v, "d mmm yyyy") & ")"
    End If

    ' the flow field for that water table: head = elevation on the water table
    SetGeom z, Y, Nx, Nz, Active, JTop
    SetDrain x, z, S, D, r0, Hd, Nx, Nz, IsDrain, True
    SolveTransStep x, w, z, Y, K, IsDrain, Active, JTop, Nx, Nz, dz, Hd, 0#, 1#, Nrate, True, H
    qd = TransDrainFlux(x, w, z, Y, K, IsDrain, Active, JTop, Nx, Nz, dz, Hd, H, Nrate)
    If (Not Held) And qd < 0 Then
        SetDrain x, z, S, D, r0, Hd, Nx, Nz, IsDrain, False
        SolveTransStep x, w, z, Y, K, IsDrain, Active, JTop, Nx, Nz, dz, Hd, 0#, 1#, Nrate, True, H
    End If
    ' stream function from the flows (as for the steady sheets)
    ReDim Fh(1 To Nx - 1, 1 To Nz), Pv(1 To Nx - 1, 1 To Nz)
    For i = 1 To Nx - 1
        acc = 0
        For j = 1 To Nz
            Fh(i, j) = 0
            If Active(i, j) And Active(i + 1, j) Then
                Fh(i, j) = FlowCond(i, j, i + 1, j, x, w, z, Y, JTop, K, dz) * (H(i, j) - H(i + 1, j))
            End If
            Pv(i, j) = acc + Fh(i, j) / 2
            acc = acc + Fh(i, j)
        Next j
    Next i
    For i = 1 To Nx
        For j = 1 To Nz
            PsiOK(i, j) = Active(i, j) And Not IsDrain(i, j)
            Psi(i, j) = 0
            If PsiOK(i, j) Then
                If i > 1 And i < Nx Then
                    xl = (x(i - 1) + x(i)) / 2: xr = (x(i) + x(i + 1)) / 2
                    t = (x(i) - xl) / (xr - xl)
                    Psi(i, j) = (1 - t) * Pv(i - 1, j) + t * Pv(i, j)
                End If
            End If
        Next j
    Next i

    ' grids for the drawing routine
    Set wg = GetOrAddSheet(SHEET_TRGRIDS, ws)
    wg.Cells.ClearContents
    rPsi = 1 + Nz + 4
    rK = rPsi + Nz + 4
    WriteGridBlock wg, 1, "Head H (ft) on day " & dy & DateTxt, H, Active, x, z, Nx, Nz, 1#
    WriteGridBlock wg, rPsi, "Stream function Psi (ft2/day) - blank inside the drain", Psi, PsiOK, x, z, Nx, Nz, 1#
    WriteGridBlock wg, rK, "Conductivity K (in/hr)", K, Active, x, z, Nx, Nz, 1# / FTDAY_PER_INHR
    wg.Cells(rK + Nz + 4, 1).Value = "Water table y (ft) at each column"
    ReDim arr(1 To 1, 1 To Nx)
    For i = 1 To Nx: arr(1, i) = Y(i): Next i
    wg.Cells(rK + Nz + 5, 2).Resize(1, Nx).Value = arr
    wg.Cells(rK + Nz + 5, 1).Value = "y"

    ' water-table profile for the day and at the start (E:G)
    ws.Range("E1:G2000").ClearContents
    ws.Range("E1").Value = "x (ft)"
    ws.Range("F1").Value = "y, day " & dy & " (ft)"
    ws.Range("G1").Value = "y, start (ft)"
    ReDim arr(1 To Nx, 1 To 3)
    For i = 1 To Nx
        arr(i, 1) = x(i): arr(i, 2) = Y(i): arr(i, 3) = Y0(i)
    Next i
    ws.Range("E2").Resize(Nx, 3).Value = arr

    ws.Range("J8").Value = "day " & dy & DateTxt & ": water table midway " & Format(Ground - Y(1), "0.00") & " ft below ground"
    If Held Then
        ws.Range("J8").Value = ws.Range("J8").Value & "; level held " & Format(Ground - Hd, "0.00") & " ft below ground"
        Title = "Day " & dy & DateTxt & ", level held at the drains: " & ws.Range("J3").Value & " equal head drops, " & _
                ws.Range("J4").Value & " equal flow channels (vertical exaggeration " & ws.Range("C16").Value & "x)"
        DrawFlowNetCore ws, SHEET_TRGRIDS, SHEET_TRDATA, False, Hd, Title
    Else
        Title = "Day " & dy & DateTxt & ", free drainage: " & ws.Range("J3").Value & " equal head drops, " & _
                ws.Range("J4").Value & " equal flow channels (vertical exaggeration " & ws.Range("C16").Value & "x)"
        DrawFlowNetCore ws, SHEET_TRGRIDS, SHEET_TRDATA, False, -1, Title
    End If
    UpdateProfileChart ws, Nx, False, "Day " & dy, "Start", "Water table on day " & dy & DateTxt & " and at the start"
    ' keep the profile chart under the results, clear of the charts on the right
    On Error Resume Next
    With ws.ChartObjects(CHART_PROFILE)
        .Left = ws.Range("I38").Left
        .Top = ws.Range("I38").Top
    End With
    Err.Clear
    On Error GoTo 0
End Sub

'--- transient helpers ---------------------------------------------------------
Private Function ETFactor(ByVal depth As Double, ByVal dFull As Double, ByVal dExt As Double) As Double
    If depth <= dFull Then
        ETFactor = 1
    ElseIf depth >= dExt Then
        ETFactor = 0
    Else
        ETFactor = (dExt - depth) / (dExt - dFull)
    End If
End Function

Private Sub SetGeom(ByRef z() As Double, ByRef Y() As Double, ByVal Nx As Long, ByVal Nz As Long, _
                    ByRef Active() As Boolean, ByRef JTop() As Long)
    Dim i As Long, j As Long
    For i = 1 To Nx
        JTop(i) = 1
        For j = 1 To Nz
            Active(i, j) = (z(j) <= Y(i) + 0.000000001)
            If Active(i, j) Then JTop(i) = j
        Next j
        Active(i, 1) = True
    Next i
End Sub

' Marks the drain nodes (the disc of radius r0 about (S, D) at or below the
' drain water level Hd); with DrainOn = False there are none.
Private Sub SetDrain(ByRef x() As Double, ByRef z() As Double, ByVal S As Double, ByVal D As Double, _
                     ByVal r0 As Double, ByVal Hd As Double, ByVal Nx As Long, ByVal Nz As Long, _
                     ByRef IsDrain() As Boolean, ByVal DrainOn As Boolean)
    Dim i As Long, j As Long
    For i = 1 To Nx
        For j = 1 To Nz
            IsDrain(i, j) = DrainOn And ((x(i) - S) ^ 2 + (z(j) - D) ^ 2 <= r0 * r0 + 0.000000000001) _
                            And (z(j) <= Hd + 0.000000001)
        Next j
    Next i
End Sub

' One implicit time step (or, with DirTop, the flow field with head =
' elevation on the water table).  Fills H at the wet nodes.
Private Sub SolveTransStep(ByRef x() As Double, ByRef w() As Double, ByRef z() As Double, ByRef Y() As Double, _
                           ByRef K() As Double, ByRef IsDrain() As Boolean, ByRef Active() As Boolean, _
                           ByRef JTop() As Long, ByVal Nx As Long, ByVal Nz As Long, ByVal dz As Double, _
                           ByVal Hd As Double, ByVal Sy As Double, ByVal dt As Double, ByRef Nrate() As Double, _
                           ByVal DirTop As Boolean, ByRef H() As Double)
    Dim n As Long, bw As Long, i As Long, j As Long, p As Long, nb As Long, i2 As Long, j2 As Long
    Dim c As Double, diag As Double, st As Double
    Dim Ab() As Double, rhs() As Double, xs() As Double
    n = Nx * Nz: bw = Nx
    ReDim Ab(1 To n, -bw To bw)
    ReDim rhs(1 To n)
    For j = 1 To Nz
        For i = 1 To Nx
            p = PIdx(i, j, Nx)
            If Not Active(i, j) Then
                Ab(p, 0) = 1: rhs(p) = 0
            ElseIf IsDrain(i, j) Then
                Ab(p, 0) = 1: rhs(p) = Hd
            ElseIf DirTop And j = JTop(i) Then
                Ab(p, 0) = 1: rhs(p) = Y(i)
            Else
                diag = 0
                For nb = 1 To 4
                    Select Case nb
                        Case 1: i2 = i - 1: j2 = j
                        Case 2: i2 = i + 1: j2 = j
                        Case 3: i2 = i: j2 = j - 1
                        Case Else: i2 = i: j2 = j + 1
                    End Select
                    If i2 >= 1 And i2 <= Nx And j2 >= 1 And j2 <= Nz Then
                        If Active(i2, j2) Then
                            c = FlowCond(i, j, i2, j2, x, w, z, Y, JTop, K, dz)
                            diag = diag + c
                            If IsDrain(i2, j2) Then
                                rhs(p) = rhs(p) + c * Hd
                            ElseIf DirTop And j2 = JTop(i2) Then
                                rhs(p) = rhs(p) + c * Y(i2)
                            Else
                                Ab(p, PIdx(i2, j2, Nx) - p) = Ab(p, PIdx(i2, j2, Nx) - p) - c
                            End If
                        End If
                    End If
                Next nb
                If j = JTop(i) Then
                    st = Sy * w(i) / dt
                    diag = diag + st
                    rhs(p) = rhs(p) + st * Y(i) + Nrate(i) * w(i)
                End If
                If diag = 0 Then diag = 1
                Ab(p, 0) = diag
            End If
        Next i
    Next j
    BandSolve Ab, rhs, n, bw, xs
    For j = 1 To Nz
        For i = 1 To Nx
            If Active(i, j) Then H(i, j) = xs(PIdx(i, j, Nx)) Else H(i, j) = 0
        Next i
    Next j
End Sub

' Flow into the drain nodes (positive = drainage, negative = supply), per ft
' of drain: from the neighbouring nodes, plus net recharge on the columns
' whose top node is in the drain.
Private Function TransDrainFlux(ByRef x() As Double, ByRef w() As Double, ByRef z() As Double, ByRef Y() As Double, _
                                ByRef K() As Double, ByRef IsDrain() As Boolean, ByRef Active() As Boolean, _
                                ByRef JTop() As Long, ByVal Nx As Long, ByVal Nz As Long, ByVal dz As Double, _
                                ByVal Hd As Double, ByRef H() As Double, ByRef Nrate() As Double) As Double
    Dim i As Long, j As Long, nb As Long, i2 As Long, j2 As Long, f As Double
    f = 0
    For i = 1 To Nx
        For j = 1 To Nz
            If IsDrain(i, j) And Active(i, j) Then
                If j = JTop(i) Then f = f + Nrate(i) * w(i)
                For nb = 1 To 4
                    Select Case nb
                        Case 1: i2 = i - 1: j2 = j
                        Case 2: i2 = i + 1: j2 = j
                        Case 3: i2 = i: j2 = j - 1
                        Case Else: i2 = i: j2 = j + 1
                    End Select
                    If i2 >= 1 And i2 <= Nx And j2 >= 1 And j2 <= Nz Then
                        If Active(i2, j2) And Not IsDrain(i2, j2) Then
                            f = f + FlowCond(i, j, i2, j2, x, w, z, Y, JTop, K, dz) * (H(i2, j2) - Hd)
                        End If
                    End If
                Next nb
            End If
        Next j
    Next i
    TransDrainFlux = f
End Function

' Reads the K-by-layer table (B19 down) when UseVarK; appends any problems to Msg.
Private Sub ReadLayers(ByVal ws As Worksheet, ByVal UseVarK As Boolean, ByRef nLay As Long, _
                       ByRef LayBot() As Double, ByRef LayK() As Double, ByRef Msg As String)
    Dim v As Variant
    nLay = 0
    ReDim LayBot(1 To 1), LayK(1 To 1)
    If Not UseVarK Then Exit Sub
    Do
        v = ws.Cells(19 + nLay, 2).Value
        If IsEmpty(v) Then Exit Do
        If Not IsNumeric(v) Then Exit Do
        nLay = nLay + 1
        ReDim Preserve LayBot(1 To nLay), LayK(1 To nLay)
        LayBot(nLay) = CDbl(v)
        v = ws.Cells(18 + nLay, 3).Value
        If IsEmpty(v) Then
            Msg = Msg & vbCrLf & "- layer " & nLay & " (row " & (18 + nLay) & ") has no K"
        ElseIf Not IsNumeric(v) Then
            Msg = Msg & vbCrLf & "- layer " & nLay & " (row " & (18 + nLay) & ") has a K that is not a number"
        ElseIf CDbl(v) <= 0 Then
            Msg = Msg & vbCrLf & "- layer " & nLay & " (row " & (18 + nLay) & ") has K <= 0"
        Else
            LayK(nLay) = CDbl(v) * FTDAY_PER_INHR
        End If
        If nLay > 1 Then
            If LayBot(nLay) <= LayBot(nLay - 1) Then _
                Msg = Msg & vbCrLf & "- layer depths must increase down the table (row " & (18 + nLay) & ")"
        End If
    Loop
    If nLay = 0 Then Msg = Msg & vbCrLf & "- C13 is TRUE but the layer table (B19 down) is empty"
End Sub

Private Function GetTransSheet() As Worksheet
    Dim sh As Worksheet
    On Error Resume Next
    Set sh = ThisWorkbook.Worksheets(SHEET_TR)
    On Error GoTo 0
    If sh Is Nothing Then
        Set sh = ThisWorkbook.Worksheets.Add(Before:=ThisWorkbook.Worksheets(1))
        sh.Name = SHEET_TR
    End If
    Set GetTransSheet = sh
End Function

' Inputs and labels of the Transient sheet (defaults only into empty cells).
Private Sub TransDefaults(ByVal ws As Worksheet)
    If ws.Range("C2").Value = "" Then ws.Range("C2").Value = 66
    If ws.Range("C3").Value = "" Then ws.Range("C3").Value = 3
    If ws.Range("C4").Value = "" Then ws.Range("C4").Value = 7
    If ws.Range("C5").Value = "" Then ws.Range("C5").Value = 2
    If ws.Range("C6").Value = "" Then ws.Range("C6").Value = 2
    If ws.Range("C7").Value = "" Then ws.Range("C7").Value = 1.5
    If ws.Range("C8").Value = "" Then ws.Range("C8").Value = 21
    If ws.Range("C9").Value = "" Then ws.Range("C9").Value = 0.1
    If ws.Range("C10").Value = "" Then ws.Range("C10").Value = 0.05
    If ws.Range("C11").Value = "" Then ws.Range("C11").Value = 0.2
    If ws.Range("C12").Value = "" Then ws.Range("C12").Value = 2
    If ws.Range("C13").Value = "" Then ws.Range("C13").Value = False
    If ws.Range("C14").Value = "" Then ws.Range("C14").Value = 5
    If ws.Range("C16").Value = "" Then ws.Range("C16").Value = 10
    If ws.Range("J3").Value = "" Then ws.Range("J3").Value = 10
    If ws.Range("J4").Value = "" Then ws.Range("J4").Value = 10
    If ws.Range("J5").Value = "" Then ws.Range("J5").Value = True
    If ws.Range("J7").Value = "" Then ws.Range("J7").Value = 1
    ws.Range("A1").Value = "US units: ft, in, in/hr, in/day - TRANSIENT (daily rain and ET on the '" & SHEET_WX & "' sheet)"
    ws.Range("B2").Value = "Drain spacing L (ft)"
    ws.Range("B3").Value = "Drain depth below ground surface (ft)"
    ws.Range("B4").Value = "Depth to impermeable layer below ground surface (ft)"
    ws.Range("B5").Value = "Initial water table midway, depth below ground (ft)"
    ws.Range("B6").Value = "Drain radius r0 (in)"
    ws.Range("B7").Value = "Conductivity K, single value (in/hr)"
    ws.Range("B8").Value = "Nx: columns across the half spacing at the coarse spacing (refined near the drain)"
    ws.Range("B9").Value = "Vertical step dz (ft)"
    ws.Range("B10").Value = "Drainable porosity Sy (fraction)"
    ws.Range("B11").Value = "Largest water-table move per time step (ft) - steps are split to stay below it"
    ws.Range("B12").Value = "ET in full while the water table is within (ft of the ground)"
    ws.Range("B13").Value = "Use K by layer, table below (TRUE/FALSE)"
    ws.Range("B14").Value = "ET falls to zero at water-table depth (ft) (extinction depth)"
    ws.Range("B15").Value = ""
    ws.Range("B16").Value = "Vertical exaggeration factor (flow net)"
    ws.Range("B18").Value = "Depth to bottom of layer below ground (ft)"
    ws.Range("C18").Value = "K (in/hr)"
    ws.Range("I2").Value = "Flow net drawing"
    ws.Range("I3").Value = "Number of equal head drops (equipotentials)"
    ws.Range("I4").Value = "Number of equal flow channels (streamlines)"
    ws.Range("I5").Value = "Show the full spacing, drain to drain (TRUE/FALSE)"
    ws.Range("I7").Value = "Day to show (slider below, or type it and run ShowDay)"
End Sub

' The day slider (a scroll bar linked to J7 that runs ShowDay when moved).
Private Sub TransSlider(ByVal ws As Worksheet, ByVal nDays As Long)
    Dim sb As Object
    On Error Resume Next
    Set sb = ws.ScrollBars("Day slider")
    If sb Is Nothing Then
        Set sb = ws.ScrollBars.Add(ws.Range("I9").Left, ws.Range("I9").Top, ws.Range("I9").Width + ws.Range("J9").Width, 16)
        sb.Name = "Day slider"
    End If
    sb.Min = 1
    sb.Max = nDays
    sb.SmallChange = 1
    sb.LargeChange = 7
    sb.LinkedCell = "$J$7"
    sb.OnAction = "ShowDay"
    Err.Clear
    On Error GoTo 0
End Sub

' Time-series charts: rain (drawn as bars) with the drain flow, and the water
' table midway, each with a marker on the selected day.  All XY scatter, with
' the day on the x axis.  The rain bars are vertical segments written to
' columns N:O of Daily results (day, 0 / day, rain / blank).
Private Sub TransTimeCharts(ByVal ws As Worksheet, ByVal wr As Worksheet, ByVal nDays As Long)
    Dim co As ChartObject, ch As Chart, sr As Series, topRow As Long
    Dim bars() As Variant, dy As Long, rMax As Double, fMin As Double, fMax As Double
    ReDim bars(1 To 3 * nDays, 1 To 2)
    rMax = 0
    For dy = 1 To nDays
        bars(3 * dy - 2, 1) = dy: bars(3 * dy - 2, 2) = 0
        bars(3 * dy - 1, 1) = dy: bars(3 * dy - 1, 2) = wr.Cells(1 + dy, 3).Value
        bars(3 * dy, 1) = Empty: bars(3 * dy, 2) = Empty
    Next dy
    wr.Range("N1:O1").Value = Array("Rain bars: day", "Rain (in)")
    wr.Range("N2").Resize(3 * nDays, 2).Value = bars
    On Error Resume Next
    ws.ChartObjects(CHART_TRFLOW).Delete
    ws.ChartObjects(CHART_TRWT).Delete
    Err.Clear
    topRow = 44
    Set co = ws.ChartObjects.Add(ws.Range("L" & topRow).Left, ws.Range("L" & topRow).Top, 820, 240)
    co.Name = CHART_TRFLOW
    Set ch = co.Chart
    ch.ChartType = xlXYScatterLinesNoMarkers
    Do While ch.SeriesCollection.Count > 0
        ch.SeriesCollection(1).Delete
        If Err.Number <> 0 Then Exit Do
    Loop
    Err.Clear
    Set sr = ch.SeriesCollection.NewSeries
    sr.ChartType = xlXYScatterLinesNoMarkers
    sr.Name = "Rain (in)"
    sr.XValues = wr.Range("N2").Resize(3 * nDays, 1)
    sr.Values = wr.Range("O2").Resize(3 * nDays, 1)
    sr.Format.Line.ForeColor.RGB = RGB(120, 170, 220)
    sr.Format.Line.Weight = 3
    Set sr = ch.SeriesCollection.NewSeries
    sr.ChartType = xlXYScatterLinesNoMarkers
    sr.Name = "Drain flow (in/day; negative = supplied by the drains)"
    sr.XValues = wr.Range("A2").Resize(nDays, 1)
    sr.Values = wr.Range("E2").Resize(nDays, 1)
    sr.Format.Line.ForeColor.RGB = RGB(215, 48, 39)
    sr.Format.Line.Weight = 1.75
    Set sr = ch.SeriesCollection.NewSeries
    sr.ChartType = xlXYScatter
    sr.Name = "Selected day"
    sr.XValues = wr.Range("A2").Resize(nDays, 1)
    sr.Values = wr.Range("L2").Resize(nDays, 1)
    sr.MarkerStyle = xlMarkerStyleCircle
    sr.MarkerSize = 8
    sr.Format.Line.Visible = msoFalse
    ch.DisplayBlanksAs = xlNotPlotted
    ch.HasTitle = True
    ch.ChartTitle.Text = "Rain and drain flow"
    ch.HasLegend = True
    ch.Legend.Position = xlLegendPositionBottom
    With ch.Axes(xlCategory)
        .MinimumScale = 0
        .MaximumScale = nDays + 1
        .MajorUnit = NiceStep(nDays, 12)
        .HasMajorGridlines = False
        .HasTitle = True
        .AxisTitle.Text = "Day"
    End With
    With ch.Axes(xlValue)
        .HasTitle = True
        .AxisTitle.Text = "Rain (in), drain flow (in/day)"
    End With
    ' the water table midway (depth below ground, increasing downward)
    Set co = ws.ChartObjects.Add(ws.Range("L" & topRow).Left, ws.Range("L" & topRow).Top + 250, 820, 240)
    co.Name = CHART_TRWT
    Set ch = co.Chart
    ch.ChartType = xlXYScatterLinesNoMarkers
    Do While ch.SeriesCollection.Count > 0
        ch.SeriesCollection(1).Delete
        If Err.Number <> 0 Then Exit Do
    Loop
    Err.Clear
    Set sr = ch.SeriesCollection.NewSeries
    sr.ChartType = xlXYScatterLinesNoMarkers
    sr.Name = "Water table midway (ft below ground)"
    sr.XValues = wr.Range("A2").Resize(nDays, 1)
    sr.Values = wr.Range("G2").Resize(nDays, 1)
    sr.Format.Line.ForeColor.RGB = RGB(0, 0, 0)
    sr.Format.Line.Weight = 1.75
    Set sr = ch.SeriesCollection.NewSeries
    sr.ChartType = xlXYScatter
    sr.Name = "Selected day"
    sr.XValues = wr.Range("A2").Resize(nDays, 1)
    sr.Values = wr.Range("K2").Resize(nDays, 1)
    sr.MarkerStyle = xlMarkerStyleCircle
    sr.MarkerSize = 8
    sr.Format.Line.Visible = msoFalse
    ch.HasTitle = True
    ch.ChartTitle.Text = "Water table midway between the drains"
    ch.HasLegend = True
    ch.Legend.Position = xlLegendPositionBottom
    With ch.Axes(xlCategory)
        .MinimumScale = 0
        .MaximumScale = nDays + 1
        .MajorUnit = NiceStep(nDays, 12)
        .HasMajorGridlines = False
        .HasTitle = True
        .AxisTitle.Text = "Day"
    End With
    With ch.Axes(xlValue)
        .ReversePlotOrder = True
        .MinimumScale = 0
        .MaximumScale = CDbl(ws.Range("C4").Value)
        .HasTitle = True
        .AxisTitle.Text = "Depth below ground (ft)"
    End With
    Err.Clear
    On Error GoTo 0
End Sub
