Attribute VB_Name = "modSize"
'==========================================================================
' DAILY RESERVOIR AND FIELD BALANCE, FOR TRYING MANY SIZES
'   The same steps as the Balance sheet, in memory. With the size on Main it
'   gives the same results as the sheet.
'==========================================================================
Private nD As Long
Private aTile() As Double, aRain() As Double, aEto() As Double
Private aMon() As Integer, aDoy() As Integer, aYr() As Integer, aCrop() As Integer
Private kc(1 To 366, 1 To 2) As Double, rz(1 To 366, 1 To 2) As Double, inSeas(1 To 366, 1 To 2) As Double
Private capF(1 To 12) As Double, nit(1 To 12) As Double
Private xIrrig As Double, xTop As Double, xFloor As Double, xVol As Double, xSide As Double, xRatio As Double, xDepth As Double
Private xStart As Double, xDead As Double, xSeep As Double, xEvap As Double, xPump As Double, xEff As Double, xNet As Double
Private xTrig As Double
Private pStress(1 To 2) As Double, pKy(1 To 2) As Double, pYield(1 To 2) As Double, pPrice(1 To 2) As Double
Public gMet As Double, gLoadRed As Double, gPumpIn As Double, gGain As Double, gCaptAF As Double

' Button "Find the Best Size": runs every size on the Reservoir Size sheet
Public Sub FindBestSize()
  Dim msg As String
  If Not RunSizes() Then Exit Sub
  GoToSheet "Reservoir Size"
  msg = "Water surface that meets " & Worksheets("Settings").Range("TargetPct").Value & "% of the irrigation need: " & _
     ShowAcres(Worksheets("Reservoir Size").Range("TargetAc").Value) & vbLf & _
     "Water surface whose crop gain most exceeds its cost: " & ShowAcres(Worksheets("Reservoir Size").Range("BestNetAc").Value)
  MsgBox msg & vbLf & vbLf & "The second depends on the costs, prices and yields on Settings. Put your choice on Main.", vbInformation, "Find the Best Size"
End Sub

Private Function ShowAcres(ByVal v As Variant) As String
  If IsNumeric(v) Then ShowAcres = Format$(v, "0.0") & " acres" Else ShowAcres = LCase$(CStr(v))
End Function

Public Function RunSizes() As Boolean
  Dim o As Worksheet, i As Long, aw As Double, ac As Double, wt As Double
  Set o = Worksheets("Reservoir Size")
  Application.Calculate
  If Worksheets("Flows").Range("NDays").Value < 365 Then
     MsgBox "At least a year of daily values is needed on Flows.", vbExclamation, "Find the Best Size"
     Exit Function
  End If
  If Worksheets("Flows").Range("NMiss").Value > 0 Then
     MsgBox "Rain or reference ET is missing on some days: see Flows.", vbExclamation, "Find the Best Size"
     Exit Function
  End If
  If Not ReadInputs() Then Exit Function
  aw = Worksheets("Main").Range("AvailW").Value
  wt = Worksheets("Settings").Range("WTshare").Value
  For i = 1 To 12
     Application.StatusBar = "Trying size " & i & " of 12 ..."
     RunBalance o.Range("SizePct").Cells(i, 1).Value / 100 * Worksheets("Main").Range("Acres").Value, aw, wt
     o.Range("SizeOut").Cells(i, 1).Value = gMet
     o.Range("SizeOut").Cells(i, 2).Value = gLoadRed
     o.Range("SizeOut").Cells(i, 3).Value = gPumpIn
     o.Range("SizeOut").Cells(i, 4).Value = gGain
     o.Range("SizeOut").Cells(i, 5).Value = gCaptAF
  Next i
  ac = Worksheets("Main").Range("SurfAc").Value
  For i = 1 To 4
     RunBalance ac, aw * Choose(i, 1, 0.75, 1.25, 1), CDbl(Choose(i, wt, wt, wt, 25))
     o.Range("SensOut").Cells(i, 1).Value = gMet
     o.Range("SensOut").Cells(i, 2).Value = gLoadRed
     o.Range("SensOut").Cells(i, 3).Value = gPumpIn
     o.Range("SensOut").Cells(i, 4).Value = gGain
  Next i
  Application.Calculate
  o.Range("SizeKey").Value = o.Range("InputKey").Value
  Application.Calculate
  Application.StatusBar = False
  RunSizes = True
End Function

Private Function ReadInputs() As Boolean
  Dim m As Worksheet, s As Worksheet, v As Variant, i As Long, c As Long, uf As Double, uw As Double, mode As String, y0 As Integer, d0 As Long
  Dim k As Variant, r As Variant, w As Variant, p As Variant
  Set m = Worksheets("Main"): Set s = Worksheets("Settings")
  nD = Worksheets("Flows").Range("NDays").Value
  v = Worksheets("Flows").Range("B6:D" & nD + 5).Value
  uf = Worksheets("Flows").Range("UnitF").Value: uw = Worksheets("Flows").Range("UnitW").Value
  ReDim aTile(1 To nD): ReDim aRain(1 To nD): ReDim aEto(1 To nD)
  ReDim aMon(1 To nD): ReDim aDoy(1 To nD): ReDim aYr(1 To nD): ReDim aCrop(1 To nD)
  d0 = CLng(CDbl(Worksheets("Flows").Range("FirstDay").Value))
  y0 = Year(d0)
  mode = CStr(m.Range("CropMode").Value)
  For i = 1 To nD
     aTile(i) = Pos(v(i, 1)) * uf * m.Range("Acres").Value * 3630
     If i = 1 Then Application.StatusBar = "Reading the daily values ..."
     If IsNumeric(v(i, 2)) Then aRain(i) = v(i, 2) * uw
     aEto(i) = Pos(v(i, 3)) * uw
     aYr(i) = Year(d0 + i - 1): aMon(i) = Month(d0 + i - 1)
     aDoy(i) = d0 + i - 1 - CLng(CDbl(DateSerial(aYr(i), 1, 1))) + 1
     If mode = "Corn" Then
        aCrop(i) = 1
     ElseIf mode = "Soybean" Then
        aCrop(i) = 2
     Else
        aCrop(i) = 1 + (aYr(i) - y0) Mod 2
     End If
  Next i
  k = Worksheets("Crop Curves").Range("KcTab").Value
  r = Worksheets("Crop Curves").Range("RootTab").Value
  w = Worksheets("Crop Curves").Range("WinTab").Value
  For i = 1 To 366
     For c = 1 To 2
        kc(i, c) = k(i, c): rz(i, c) = r(i, c): inSeas(i, c) = w(i, c)
     Next c
  Next i
  For i = 1 To 12
     capF(i) = s.Range("CapM").Cells(i, 1).Value / 100
     nit(i) = s.Range("NitM").Cells(i, 1).Value
  Next i
  p = s.Range("CropP").Value
  For c = 1 To 2
     pStress(c) = p(11, c) / 100: pKy(c) = p(12, c): pYield(c) = p(13, c): pPrice(c) = p(14, c)
  Next c
  xIrrig = m.Range("IrrigAc").Value: xSide = m.Range("SideZ").Value: xDepth = m.Range("WaterD").Value
  xRatio = s.Range("LenRatio").Value: xStart = s.Range("StartPct").Value / 100: xDead = s.Range("DeadPct").Value / 100
  xSeep = m.Range("SeepRate").Value: xEvap = s.Range("EvapK").Value: xPump = m.Range("InletCfs").Value * 86400
  xEff = m.Range("IrrEff").Value / 100: xNet = m.Range("IrrRate").Value * xEff: xTrig = s.Range("TrigPct").Value / 100
  If xIrrig <= 0 Or xEff <= 0 Or xRatio <= 0 Or xSide <= 0 Then
     Application.StatusBar = False
     MsgBox "Check the irrigated area, the irrigation and the side slope on Main.", vbExclamation, "Find the Best Size"
     Exit Function
  End If
  ReadInputs = True
End Function

Private Function Pos(ByVal v As Variant) As Double
  If IsNumeric(v) Then If v > 0 Then Pos = v
End Function

' One reservoir over the whole record; the results go to gMet, gLoadRed, gPumpIn, gGain, gCaptAF
Public Sub RunBalance(ByVal acres As Double, ByVal awc As Double, ByVal wtPct As Double)
  Dim i As Long, c As Integer, dy As Integer, w As Double, l As Double, d As Double, s As Double, di As Double, dr As Double, df As Double
  Dim taw As Double, etc As Double, ar As Double, ev As Double, sp As Double, b As Double, wantI As Double, wantF As Double, app As Double, got As Double
  Dim x As Double, a As Double, up As Double, tTile As Double, tGot As Double, tApp As Double, tNeed As Double, nAll As Double, nGot As Double
  Dim yE As Double, yI As Double, yR As Double
  w = Sqr(acres * 43560 / xRatio): l = w * xRatio
  d = (w - 10) / (2 * xSide)
  If d > xDepth Then d = xDepth
  If d < 0.1 Then d = 0.1
  xTop = acres * 43560
  xFloor = Pos(w - 2 * xSide * d) * Pos(l - 2 * xSide * d)
  xVol = d / 6 * (xTop + xFloor + 4 * Pos(w - xSide * d) * Pos(l - xSide * d))
  up = 1 - wtPct / 100
  s = xVol * xStart
  gGain = 0
  For i = 1 To nD
     c = aCrop(i): dy = aDoy(i)
     taw = awc * rz(dy, c): etc = kc(dy, c) * aEto(i)
     ar = Sqr(xFloor ^ 2 + (xTop ^ 2 - xFloor ^ 2) * s / xVol)
     ev = aEto(i) * xEvap / 12 * ar: If ev > s Then ev = s
     sp = xSeep / 12 * ar: If sp > s - ev Then sp = s - ev
     b = s + aRain(i) / 12 * xTop - ev - sp
     wantI = 0: wantF = 0
     If inSeas(dy, c) = 1 Then
        If di >= xTrig * taw Then wantI = di: If wantI > xNet Then wantI = xNet
        If df >= xTrig * taw Then wantF = df: If wantF > xNet Then wantF = xNet
     End If
     app = wantI / xEff * xIrrig * 3630
     If app > Pos(b - xVol * xDead) Then app = Pos(b - xVol * xDead)
     got = aTile(i) * capF(aMon(i))
     If got > xPump Then got = xPump
     If got > Pos(xVol - (b - app)) Then got = Pos(xVol - (b - app))
     s = b - app + got: If s > xVol Then s = xVol
     ' the field with this reservoir
     x = Pos(di - aRain(i) - app * xEff / (xIrrig * 3630))
     a = etc * Stress(x, taw, c)
     di = x + a * up: If di > taw Then di = taw
     If inSeas(dy, c) = 1 Then yE = yE + etc: yI = yI + a
     ' without irrigation
     x = Pos(dr - aRain(i))
     a = etc * Stress(x, taw, c)
     dr = x + a * up: If dr > taw Then dr = taw
     If inSeas(dy, c) = 1 Then yR = yR + a
     ' with no shortage
     x = Pos(df - aRain(i) - wantF)
     df = x + etc * Stress(x, taw, c) * up: If df > taw Then df = taw
     tTile = tTile + aTile(i): tGot = tGot + got: tApp = tApp + app: tNeed = tNeed + wantF
     nAll = nAll + aTile(i) * nit(aMon(i)): nGot = nGot + got * nit(aMon(i))
     If i = nD Then
        dy = 0
     ElseIf aYr(i + 1) <> aYr(i) Then
        dy = 0
     End If
     If dy = 0 Then                           ' end of a year: the yields
        If yE > 0 Then gGain = gGain + pYield(c) * (Pos(1 - pKy(c) * (1 - yI / yE)) - Pos(1 - pKy(c) * (1 - yR / yE))) * pPrice(c) * xIrrig
        yE = 0: yI = 0: yR = 0
     End If
  Next i
  gGain = gGain / (nD / 365.25)
  gPumpIn = tApp / 3630 / xIrrig / (nD / 365.25)
  gCaptAF = tGot / 43560 / (nD / 365.25)
  If tNeed > 0 Then gMet = (tApp / 3630 / xIrrig) / (tNeed / xEff) Else gMet = 1
  If nAll > 0 Then gLoadRed = nGot / nAll Else gLoadRed = 0
End Sub

Private Function Stress(ByVal x As Double, ByVal taw As Double, ByVal c As Integer) As Double
  Dim k As Double
  k = (taw - x) / ((1 - pStress(c)) * taw)
  If k > 1 Then k = 1
  If k < 0 Then k = 0
  Stress = k
End Function
