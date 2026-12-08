Attribute VB_Name = "Module1"
#If VBA7 Then
    Private Declare PtrSafe Sub Sleep Lib "kernel32" (ByVal ms As LongPtr)
#Else
    Private Declare Sub Sleep Lib "kernel32" (ByVal ms As Long)
#End If
'==========================================================================
' ONLINE SOIL DATA (declarations)
'==========================================================================
Private Const SDA_URL As String = "https://sdmdataaccess.sc.egov.usda.gov/Tabular/post.rest"
Private Const NA As Double = -9999#

Private Type SLayer
    top As Double
    bot As Double
    sand As Double
    silt As Double
    clay As Double
    ks As Double          ' cm/hr, NA if missing
    db As Double          ' g/cm3, NA if missing
    nm As String          ' horizon name(s)
    tex As String         ' USDA texture class
End Type

' soil-preparation working arrays (one row per DRAINMOD layer)
Private spNL As Integer
Private spBot() As Double
Private spKs() As Double
Private spT() As Double          ' theta  (layer, point)
Private spH() As Double          ' suction cm, positive (layer, point)
Private spNP() As Integer
Private mqN() As Integer
Private mqT() As Double          ' theta grid (layer, i), i=1 is saturation
Private mqH() As Double          ' suction at theta grid
Private mqK() As Double          ' Millington-Quirk conductivity, cm/hr

Function SUMMonthly(YR1, MN1)
'Dim RangeN As Range, RangeY As Range
Dim I1 As Long, I2 As Long, Lday As Long
Dim StI1 As String, StI2 As String
'RangeN = Worksheets("Loads").Range("NitrateRemoved")
'RangeY = Worksheets("Loads").Range("DatesCovered")
 
 
 
' days in the month (30 for April, June, September and November; 28/29 for February)
Lday = Day(DateSerial(YR1, MN1 + 1, 0))
 
 I1 = DateSerial(YR1, MN1, 1): StI1 = "<" + Str(I1)
 I2 = DateSerial(YR1, MN1, Lday): StI2 = "<" + Str(I2 + 1)
 
QrZ = (WorksheetFunction.SumIf(Worksheets("Loads").Range("DatesCovered"), StI2, Worksheets("Loads").Range("DailyFlows")) _
- WorksheetFunction.SumIf(Worksheets("Loads").Range("DatesCovered"), StI1, Worksheets("Loads").Range("DailyFlows"))) / Lday   ' DailyFlows are in/day

SUMMonthly = QrZ
 
End Function


Function FileExists(ByVal FileToTest As String) As Boolean
   FileExists = (Dir(FileToTest) <> "")
End Function
Sub DeleteFile(ByVal FileToDelete As String)
   If FileExists(FileToDelete) Then 'See above
      SetAttr FileToDelete, vbNormal
      Kill FileToDelete
   End If
End Sub
Function strz(DesignAmount, DesignLabel) As String
Dim STV As String
STV = Str(DesignAmount)
STV = Right(STV, Len(STV) - 1)
If DesignLabel = "Return Period (Years)" Then
   strz = STV + "-year, 24 hour flow"
Else
   strz = STV + " % of maximum tile flow"
End If
End Function
Function Strl(A_Number) As String
Dim STV As String
STV = Str(A_Number)
Strl = "<=" + Right(STV, Len(STV) - 1)
End Function

Function StrEQ(A_Number) As String
Dim STV As String
STV = Str(A_Number)
StrEQ = "=" + Right(STV, Len(STV) - 1)
End Function

Function StrMinus1(A_Number) As String
Dim STV As String
STV = Str(A_Number)
StrMinus1 = "_" + Right(STV, Len(STV) - 1)
End Function



Function ClearSettings()
Worksheets("Settings").Range("OptimizingArea") = ""
Worksheets("Settings").Range("optUpper") = ""
Worksheets("Settings").Range("optLower") = ""
' stoplog schedule: filled from the default schedule (Settings, Default
' Stoplog Schedule) only when the table is empty, so a seasonal schedule (e.g.
' from the stoplog optimization) is kept when the workbook opens or a .plt
' file is loaded
If WorksheetFunction.Count(Worksheets("Settings").Range("txtUp")) = 0 Or _
   WorksheetFunction.Count(Worksheets("Settings").Range("txtDown")) = 0 Then
  ApplyStoplogDefaults
End If
Worksheets("Settings").Range("ReducedMatrix") = ""
Worksheets("Settings").Range("ReducedMatrix").Interior.ColorIndex = 0
Worksheets("Settings").Range("ReducedMatrix").Font.Color = vbBlack
Worksheets("Settings").Columns("L:AF").EntireColumn.Hidden = True
Worksheets("Settings").TextBox2.Visible = False
End Function

Function ResetDesignPeriod()
If Worksheets("Main").OptionButton2.Value = True Then
Dim MonthSelect As Range, Counties As String, RCounty As Range
Worksheets("Main").ComboBox1.Visible = True
  Set MonthSelect = Worksheets("Design Flows").Range("DesignMonth")
Worksheets("Main").ComboBox1.Clear
For i = 1 To MonthSelect.Count
   Worksheets("Main").ComboBox1.AddItem (MonthSelect(i))
Next i
Worksheets("Main").ComboBox1.ListIndex = 0
End If

'Dim i As Integer

StateName = Worksheets("New Flow File").Range("StateName")
Counties = StateName + "Counties"
Set RCounty = Worksheets("Counties").Range(Counties)
Worksheets("New Flow File").ComboBox1.Clear
For i = 1 To RCounty.Count
   Worksheets("New Flow File").ComboBox1.AddItem (RCounty(i))
Next i
Worksheets("New Flow File").ComboBox1.ListIndex = 0
' soil comes from SSURGO at the site: the old soil dropdown is not used
On Error Resume Next
Worksheets("New Flow File").OLEObjects("ComboBox2").Visible = False
On Error GoTo 0
i = 1
Worksheets("DMData").Range("CountyName") = RCounty(i)
If Not UseOwnWeatherFiles() Then
  Worksheets("New Flow File").Range("RainfallFileName") = "(downloaded when the simulation runs)"
  Worksheets("New Flow File").Range("TemperatureFileName") = "(downloaded when the simulation runs)"
End If

End Function


Function SerialDMDay(DMDate As Single) As Date
Dim TotalDate As String, dday As Date
TotalDate = "1/1/" + Str(Int(DMDate))
dday = CInt((1000 * DMDate Mod 1000) / 1000 * 365)
serialmday = TotalDate + dday
SerialDMDay = serialmday
End Function

Function Catch(x As Single, Table As Range, _
   YCol As Integer)
    
    'Returns the interpolated number from the first column of
   'Table and the YCol column of table.
   'x - the number between two numbers in the first column of Table
   'Table - The range of values with at least YCol columns
   'YCol - the column of Table used for the Y-side of the interpolation
   
    
   Dim TableRow As Long, Temp As Variant
   Dim x0 As Double, x1 As Double, y0 As Double, y1 As Double
    
    
    'TableRow - the row of Table that is less than or equal to x
   'x0, x1, y0, y1 - the coordinates to interpolate
   
   
    'skip the error when match returns N/A
   On Error Resume Next
    
    'Find the row in Table that's less than or equal to x
   Temp = Application.WorksheetFunction.Match(x, Table.Resize(, 1), 1)
    
    'If Match returns an error, return the error
   If IsError(Temp) Then
        Catch = CVErr(Temp)
    Else

       TableRow = Temp
        
        'The first coordinates are the from the row just less than x
       x0 = Table(TableRow, 1)
        y0 = Table(TableRow, YCol)
        x1 = Table(TableRow + 1, 1)
        y1 = Table(TableRow + 1, YCol)
        'If x is the same as the row just less than (or equal to) x,
       'return the value from YCol
       If x = x1 Then
            Catch = y1
        Else
           Catch = y0
        End If
    End If
End Function
Function GetFolder(strPath As String) As String
Dim fldr As FileDialog
Dim sItem As String
ChDir "C:\"
Set fldr = Application.FileDialog(msoFileDialogFolderPicker)
With fldr
    .Title = "Select Location of Counties Database"
    .AllowMultiSelect = False
    .InitialFileName = strPath
    If .Show <> -1 Then GoTo NextCode
    sItem = .SelectedItems(1)
End With
NextCode:
GetFolder = sItem
Set fldr = Nothing
End Function

Sub SetDrainParameters()

Sheets("New Flow File").Range("DrainSpace1") = CInt(30.48 * Sheets("New Flow File").Range("DrainSpaceft"))
Sheets("New Flow File").Range("DrainDepth1") = CInt(30.48 * Sheets("New Flow File").Range("DrainDepthft"))
Sheets("DMData").Range("DrainSpace") = CInt(30.48 * Sheets("New Flow File").Range("DrainSpaceft"))
Sheets("DMData").Range("DrainDepth") = CInt(30.48 * Sheets("New Flow File").Range("DrainDepthft"))


End Sub

Public Sub PROJC()

Dim strSinFile As String, StrSoil As String
Dim strRaiFile As String, CurPath As String
Dim strTemFile As String, InFile As String
Dim strGen As String

InFile = "Run"
CurPath = Sheets("New Flow File").Range("CurrentPath")
StrSoil = Sheets("New Flow File").Range("SoilFileName")
StateName = Sheets("New Flow File").Range("StateName")
RainName = Sheets("New Flow File").Range("RainfallFileName")
TempName = Sheets("New Flow File").Range("TemperatureFileName")
intWTMflag = Sheets("New Flow File").Range("IntWTMFlag")
intCropflag = Sheets("New Flow File").Range("IntCropflag")

    strProjFile = CurPath & "\inputs\" & InFile & 0 & ".prj"
    strGenFile = CurPath & "\inputs\" & InFile & 0 & ".gen"

Worksheets("DMData").Range("strProjFile") = strProjFile

strSinFile = StrSoil & ".sin"
strMisFile = StrSoil & ".mis"
strWdvFile = StrSoil & ".wdv"
If StateName = "Other" Then StateName = "Illinois"

Open strProjFile For Output As #6

Print #6, "[Options]"
Print #6, "Project=0"


Print #6, "Yield=1"
Print #6, "PET=1"
Print #6, "CREAMS=0"
Print #6, "Runoff=0"
Print #6, "SoilTemp=1"
Print #6, "[General]"
strGen = "Hydrology=" & strGenFile
Print #6, strGen
Print #6, "Runoff="
Print #6, "FieldRatio=0"
Print #6, "Nitrogen="; CurPath & "\" & StateName & "\inputs\"; InFile; ".dmn"; ""
Print #6, "Salinity="
Print #6, "[Soils]"
Print #6, "SoilFile="; Sheets("DMData").Range("SinPath"); ""
Print #6, "SoilWater="; Sheets("DMData").Range("MisPath"); ""
Print #6, "VolDrained="; Sheets("DMData").Range("WdvPath"); ""
Print #6, "[Weather]"
Print #6, "Rainfall="; Sheets("DMData").Range("RaiPath"); ""
Print #6, "Temperature="; Sheets("DMData").Range("TemPath"); ""
Print #6, "PET="
Print #6, "[Crops]"
If intCropflag = 1 Then
    Print #6, "NumCrop=1"
    If intWTMflag = 0 Then
        Print #6, "Crop1="; CurPath & "\crops\corn.cin"; ""
    Else
        Print #6, "Crop1="; CurPath & "\crops\cornWT.cin"; ""
    End If
End If

If intCropflag = 3 Then
    Print #6, "NumCrop=2"
    If intWTMflag = 0 Then
        Print #6, "Crop1="; CurPath & "\crops\corn.cin"; ""
        Print #6, "Crop2="; CurPath & "\crops\soybeans.cin"; ""
    Else
        Print #6, "Crop1="; CurPath & "\crops\cornWT.cin"; ""
        Print #6, "Crop2="; CurPath & "\crops\soybeansWT.cin"; ""
    End If
End If
Close #6

End Sub


Public Sub GENC()

Dim Temp(100), Theta(100)
'Dim strEffectiveDepth As String, strW As String, strDrainSpacing As String
'Dim strDrainDepth As String
InFile = "Run"
CurPath = Sheets("New Flow File").Range("CurrentPath")
StrSoil = Sheets("New Flow File").Range("SoilFileName")
StateName = Sheets("New Flow File").Range("StateName")
County = Sheets("DMData").Range("CountyName")
RainName = Sheets("New Flow File").Range("RainfallFileName")
TempName = Sheets("New Flow File").Range("TemperatureFileName")
intWTMflag = Sheets("New Flow File").Range("IntWTMFlag")
intCropflag = Sheets("New Flow File").Range("IntCropflag")

If intCropflag = 3 Then strSelectedCrop = "Corn/Soybean"
If intCropflag = 1 Then strSelectedCrop = "Continuous Corn"

    strGenFile = CurPath & "\inputs\" & InFile & 0 & ".gen"
    


'Call Weather

strWeather1 = Sheets("DMData").Range("strWeather1")
strWeather2 = Sheets("DMData").Range("strWeather2")
strWeather3 = Sheets("DMData").Range("strWeather3")
strPET = Sheets("DMData").Range("strPET")
Open strGenFile For Output As #7

Print #7, "*** Job Title ***"
Print #7, County; " - "; StrSoil; " - "; strSelectedCrop
Print #7, strGenFile
Print #7, "*** Printout and Input Control ***"
Print #7, " 1 101 "; CurPath & "\outputs"; ""
Print #7, "*** Climate ***"
Print #7, strWeather1
Print #7, strWeather2
Print #7, strWeather3
Print #7, strPET
Print #7, "*** Drainage System Design ***"; Tab(77); ""
If intWTMflag = 1 Then
    Print #7, " " & WMCode()      ' 2 = controlled drainage (DWM), 3 = subirrigation
Else
    Print #7, " 1"
End If

'Call Soilss
Call DrainageDesign

strDrainage1 = Sheets("DMData").Range("strDrainage1")
Print #7, strDrainage1

Print #7, "           0    0.000000E+00    0.000000E+00"
Print #7, "           0    0.000000E+00    0.000000E+00    0.000000E+00"
Print #7, "           0    0.000000E+00    0.000000E+00    0.000000E+00    0.000000E+00"
Print #7, "      1.00       .10       .00"
Print #7, " 1160 1160 1160 1160 1160 1160 1160 1160 1160 1160 1160 1160"
Print #7, "*** Soils ***"




strSoils1 = Sheets("DMData").Range("strSoils1")
strSoils2 = Sheets("DMData").Range("strSoils2")
strT1 = Sheets("DMData").Range("strT1")
strT2 = Sheets("DMData").Range("strT2")
strT3 = Sheets("DMData").Range("strT3")
strT4 = Sheets("DMData").Range("strT4")
strT5 = Sheets("DMData").Range("strT5")
strT6 = Sheets("DMData").Range("strT6")
strT7 = Sheets("DMData").Range("strT7")
strT8 = Sheets("DMData").Range("strT8")
strT9 = Sheets("DMData").Range("strT9")
strT10 = Sheets("DMData").Range("strT10")
strT11 = Sheets("DMData").Range("strT11")


Print #7, strSoils1
Print #7, strSoils2
Print #7, "99     .00"
Print #7, "*** Traficability ***"
Print #7, " 415 9 1 814               2.0       2.0       1.0"
Print #7, "12311231 820               2.0       2.0       1.0"
If intCropflag = 1 Or 3 Then
    Print #7, "*** Crop ***"
    Print #7, "      .175"
    Print #7, " 4101030       30.00"
    Print #7, " 4101030"
    Print #7, "7"
    Print #7, " 1 1  4.00 5 1  7.00 630 80.00 716 90.00 831 90.0010 1  7.001231  4.00"
Else
    Print #7, "*** Crop ***"
    Print #7, "      .175"
    Print #7, " 5 1 915       30.00"
    Print #7, " 5 1 915"
    Print #7, "7"
    Print #7, " 1 1  4.00 5 1  7.00 630 80.00 716 90.00 831 90.0010 1  7.001231  4.00"
End If
Print #7, "*** Wastewater Irrigation ***"
Print #7, " 0    0 0 365   0  0"
Print #7, " 0 0       0 0       0 0       0 0"
Print #7, "    .00000    .00000  .00  .00  .00  .00  .00  .00  .00  .00  .00  .00  .00  .00"
Print #7, "WET *** Wetlands Information ***"
Print #7, "0"
Print #7, "   1 365"
Print #7, " 30.0  14"
Print #7, "COM *** Combo Drainage Weir Settings ***"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, " 0  0  0    .0"
Print #7, "FPE *** Fixed Avg Daily PET for the month(cm) ***"
Print #7, "    1.00    1.00    1.00    1.00    1.00    1.00    1.00    1.00    1.00    1.00    1.00    1.00"
Print #7, "MRA *** Monthly Ranking ***"
Print #7, "0"
Print #7, "FAC *** Daily PET Factors ***"
Print #7, "0"
Print #7, "STM *** Soil Temperature ***"
Print #7, "      ZA      ZB     TKA     TKB      TB    TLAG   TSNOW   TMELT    CDEG    CICE"
Print #7, "   1.200   1.168    .260   1.248    10.0     8.0    -1.1     2.0     6.0      .2"
Print #7, "Initial Soil Temperature"
Print #7, "2"
Print #7, "    .0   -4.40"
Print #7, " 500.0   10.00"
Print #7, "Initial snow depth(m) & density(kg/m3)"
Print #7, "      .00   100.00"
Print #7, "Freezing characteristic curve"
Print #7, "11"
Print #7, strT1
Print #7, strT2
Print #7, strT3
Print #7, strT4
Print #7, strT5
Print #7, strT6
Print #7, strT7
Print #7, strT8
Print #7, strT9
Print #7, strT10
Print #7, strT11

Close #7

End Sub

Public Sub Weather()
'Builds (or reuses) the DRAINMOD weather files for the site from Daymet (or
'uses your own .RAI/.TEM files), then sets the climate lines of the .gen file:
'years, latitude, Thornthwaite heat index and the monthly PET factors.

Dim siteLat As Double, siteLon As Double, latitude As String, heatindex As Long
Dim r11$, t11$, strPET As String, i As Integer
Dim RYear1, RYear2, RMonth2, TYear1, TYear2, TMonth2, YearLow, YearHigh, MonthHigh

' ---- download / reuse the .RAI and .TEM files
EnsureWeatherFiles
GetSite siteLat, siteLon
latitude = LatDDMM(siteLat)

r11$ = Sheets("DMData").Range("RaiPath")
Call SetRainfile(r11$)
RYear1 = Sheets("DMData").Range("RYear1")
RYear2 = Sheets("DMData").Range("RYear2")
RMonth2 = Sheets("DMData").Range("RMonth2")

t11$ = Sheets("DMData").Range("TemPath")
Call SetTemperature(t11$)
TYear1 = Sheets("DMData").Range("TYear1")
TYear2 = Sheets("DMData").Range("TYear2")
TMonth2 = Sheets("DMData").Range("TMonth2")

YearLow = RYear1
If TYear1 > YearLow Then YearLow = TYear1
YearHigh = RYear2
If TYear2 < YearHigh Then YearHigh = TYear2
If YearHigh < YearLow Then
 MsgBox ("Temperature and Rainfall files do not have overlapping years")
End If
MonthHigh = RMonth2
If TMonth2 < MonthHigh Then MonthHigh = TMonth2

' Thornthwaite heat index from the temperatures in the .TEM file
heatindex = HeatIndexFromTem(t11$)

' annual air temperature wave for the soil (water) temperature options on Settings
Dim airMean As Double, airAmp As Double, airPeak As Double
AirTempWave t11$, airMean, airAmp, airPeak
Sheets("Settings").Range("AirTMean") = Round(airMean, 1)
Sheets("Settings").Range("AirTAmp") = Round(airAmp, 1)
Sheets("Settings").Range("AirTPeak") = Round(airPeak, 0)

strWeather3 = Str(YearLow) & "  1" & Str(YearHigh) & Str(MonthHigh) & latitude & "  " & Str(heatindex) & " 0"
strWeather3 = Right(strWeather3, Len(strWeather3) - 1)

' monthly PET correction factors at the site (observed-climate grid)
strPET = ""
For i = 1 To 12
  strPET = strPET & NumStr(Round(PetFactorObs(i, siteLat, siteLon), 2), 2) & " "
Next i

 Sheets("DMData").Range("strWeather3") = strWeather3
 Sheets("DMData").Range("strPET") = strPET

End Sub

Sub SetRainfile(rnfile$)
    Open rnfile$ For Input As 1
    
      Line Input #1, Rr$
      RID$ = Mid$(Rr$, 1, 6)
      strWeather1 = RID$ & " " & rnfile$
      RYear1 = Val(Mid$(Rr$, 8, 4))
      RMonth1 = Val(Mid$(Rr$, 12, 2))
      
      While Not EOF(1)
        Line Input #1, Rr$
      Wend
      
      RYear2 = Val(Mid$(Rr$, 8, 4))
      RMonth2 = Val(Mid$(Rr$, 12, 2))
      
    Close 1
    
 Sheets("DMData").Range("strWeather1") = strWeather1
 Sheets("DMData").Range("RYear1") = RYear1
 Sheets("DMData").Range("RYear2") = RYear2
 Sheets("DMData").Range("RMonth1") = RMonth1
 Sheets("DMData").Range("RMonth2") = RMonth2
 
End Sub

Sub SetTemperature(tnfile$)
    Open tnfile$ For Input As 1
    
      Line Input #1, T$
      TID$ = Mid$(T$, 1, 6)
      strWeather2 = TID$ & " " & tnfile$
      TYear1 = Val(Mid$(T$, 8, 4))
      TMonth1 = Val(Mid$(T$, 12, 2))
      
      While Not EOF(1)
        Line Input #1, T$
        If InStr(T$, TID$) > 0 Then
          TYear2 = Val(Mid$(T$, 8, 4))
          TMonth2 = Val(Mid$(T$, 12, 2))
        End If
      Wend
      
    Close 1
    
 Sheets("DMData").Range("strWeather2") = strWeather2
 Sheets("DMData").Range("TYear1") = TYear1
 Sheets("DMData").Range("TYear2") = TYear2
 Sheets("DMData").Range("TMonth1") = TMonth1
 Sheets("DMData").Range("TMonth2") = TMonth2

End Sub

Public Sub DrainageDesign()
'This Subprogram creates several lines of the general file by
'opening the corresponding soil file
'and calculating the effective depth and kirkham's G coefficient

Dim EffectiveDepth
Dim alpha, strDrain(9) As String
Dim b, h, D, Sum, p, P10, P11, P12, P13, P14, P18, C1, C2, c, a, Gee, V, L

ImpLayerDepth = Sheets("DMData").Range("ImpLayerDepth")
DrainDepth = Sheets("DMData").Range("DrainDepth")
DrainSpace = Sheets("DMData").Range("DrainSpace")
R = 0.51

ActualDepth = ImpLayerDepth - DrainDepth

If ActualDepth / DrainSpace < 0.3 And ActualDepth / DrainSpace > 0 Then
    alpha = 3.55 - 1.6 * ActualDepth / DrainSpace + 2 * (ActualDepth / DrainSpace) ^ 2
    EffectiveDepth = ActualDepth / (1 + (ActualDepth / DrainSpace) * (2.546479 * Log(ActualDepth / R) - alpha))
Else
    EffectiveDepth = DrainSpace * 3.141593 / (8 * (Log(DrainSpace / R) - 1.15))
End If

'Kirkham's G calculated using code from old version of DRAINMOD
'variable names used in old version of DRAINMOD
h = ImpLayerDepth
b = DrainDepth
L = DrainSpace

'code from old version of DRAINMOD
Sum = 0: p = 0: D = h - b
P10 = Tan(3.141593 * (2 * D - R) / (4 * h))
P11 = Tan(3.141593 * R / (4 * h))
P13 = Cos(3.141593 * R / (2 * h))
P14 = Cos(3.141593 * (2 * D - R) / 2 / h)
9480    p = p + 1
    P12 = 3.141593 * p * L / (2 * h)
    P18 = (Exp(P12) + Exp(-P12)) / 2
    C1 = (P18 + P13) * (P18 - P14): C2 = (P18 - P13) * (P18 + P14)
    c = Log(C1 / C2)
    Sum = Sum + c
If c >= 0.1 Then GoTo 9480
a = 2 * Log(P10 / P11)
Gee = a + 2 * Sum
V = Int(Gee * 100) / 100
'end of old DRAINMOD code

strDrainDepth$ = FormatNumber(DrainDepth, 2)
strEffectiveDepth$ = FormatNumber(EffectiveDepth, 2)
strDrainSpacing$ = Format(DrainSpace, "  ####.00")
strSm$ = FormatNumber(1, 2)
strDC$ = FormatNumber(5.3, 2)
strSl$ = FormatNumber(1, 2)
strKirkhamG$ = FormatNumber(V, 2)
strW$ = FormatNumber(100, 2)

strDrain(1) = strDrainDepth$
strDrain(2) = strEffectiveDepth$
strDrain(3) = strDrainSpacing$
strDrain(4) = strSm$
strDrain(5) = strDC$
strDrain(6) = strSl$
strDrain(7) = strKirkhamG$
strDrain(8) = strW$

strDrainage1 = ""
For j = 1 To 8
   For i = 1 To 10 - Len(strDrain(j))
      strDrainage1 = strDrainage1 + " "
   Next i
   strDrainage1 = strDrainage1 + strDrain(j)
Next j
'Sheets("DMData").Range ("")
Sheets("DMData").Range("strDrainage1") = strDrainage1
Sheets("DMData").Range("strDrainDepth") = strDrainDepth$
Sheets("DMData").Range("strEffectiveDepth") = strEffectiveDepth$
Sheets("DMData").Range("strDrainSpacing") = strDrainSpacing$
Sheets("DMData").Range("strSm") = strSm$
Sheets("DMData").Range("strDC") = strDC$
Sheets("DMData").Range("strSl") = strSl$
Sheets("DMData").Range("strKirkhamG") = strKirkhamG$
Sheets("DMData").Range("strW") = strW$


End Sub

Public Sub Soilss()
'Builds (or reuses) the soil files from SSURGO at the site (BuildOnlineSoil
'writes the .soi, .SIN, .MIS and .WDV files), then sets the soil lines of the
'.gen file: impermeable layer depth, five lateral conductivity layers and the
'freezing characteristic curve (as County_Simulations.xlsm).

Dim D(5), DD(5), K(5), N As Integer
Dim T As Variant, O As Variant
Dim MSDepth As Single, SDR As Single, DrainCm As Single, R As Single

Call BuildOnlineSoil

ImpLayerDepth = Sheets("DMData").Range("OnlineImpDepth")
' the soil profile must reach below the drains: stretch it if it does not
DrainCm = 30.48 * Sheets("New Flow File").Range("DrainDepthft")
MSDepth = ImpLayerDepth
If MSDepth < DrainCm Then MSDepth = Int(1.1 * DrainCm) + 1
SDR = MSDepth / ImpLayerDepth

For N = 1 To 5
    D(N) = Sheets("DMData").Range("KLayers").Cells(N, 1)
    K(N) = Sheets("DMData").Range("KLayers").Cells(N, 2)
    DD(N) = Int(D(N) * SDR) + 1
Next N

' freezing characteristic: temperature (C), unfrozen water content
T = Array(0, 0, -1, -2, -3, -4, -5, -6, -7, -8, -9, -10)
O = Array(0, 0.51, 0.199, 0.015, 0, 0, 0, 0, 0, 0, 0, 0)

R = 0.51 'Effective Radius of drain tube (default is .51)

strSoils1 = "    " & Int(ImpLayerDepth * SDR) + 1 & "       " & R
strSoils2 = Format(DD(1), " @@@.") & Format(K(1), "@@@@@") & Format(DD(2), " @@@.") & Format(K(2), "@@@@@") _
            & Format(DD(3), " @@@.") & Format(K(3), "@@@@@") & Format(DD(4), " @@@.") & Format(K(4), "@@@@@") _
            & Format(DD(5), " @@@.") & Format(K(5), "@@@@@")
strSoils2 = Replace(strSoils2, ",", ".")

strT1 = "   " & FormatNumber(T(1), 1) & Format(O(1), "     .000")
strT2 = "  " & FormatNumber(T(2), 1) & Format(O(2), "     .000")
strT3 = "  " & FormatNumber(T(3), 1) & Format(O(3), "     .000")
strT4 = "  " & FormatNumber(T(4), 1) & Format(O(4), "     .000")
strT5 = "  " & FormatNumber(T(5), 1) & Format(O(5), "     .000")
strT6 = "  " & FormatNumber(T(6), 1) & Format(O(6), "     .000")
strT7 = "  " & FormatNumber(T(7), 1) & Format(O(7), "     .000")
strT8 = "  " & FormatNumber(T(8), 1) & Format(O(8), "     .000")
strT9 = "  " & FormatNumber(T(9), 1) & Format(O(9), "     .000")
strT10 = "  " & FormatNumber(T(10), 1) & Format(O(10), "     .000")
strT11 = " " & FormatNumber(T(11), 1) & Format(O(11), "     .000")

 Sheets("DMData").Range("strSoils1") = strSoils1
 Sheets("DMData").Range("strSoils2") = strSoils2
 Sheets("DMData").Range("strT1") = strT1
 Sheets("DMData").Range("strT2") = strT2
 Sheets("DMData").Range("strT3") = strT3
 Sheets("DMData").Range("strT4") = strT4
 Sheets("DMData").Range("strT5") = strT5
 Sheets("DMData").Range("strT6") = strT6
 Sheets("DMData").Range("strT7") = strT7
 Sheets("DMData").Range("strT8") = strT8
 Sheets("DMData").Range("strT9") = strT9
 Sheets("DMData").Range("strT10") = strT10
 Sheets("DMData").Range("strT11") = strT11
 ' same (stretched) depth as the .gen file, for the effective depth and
 ' Kirkham's G in DrainageDesign
 Sheets("DMData").Range("ImpLayerDepth") = Int(ImpLayerDepth * SDR) + 1
End Sub
Function Roughness(PipeType As Integer, PipeSize As Single) As Single
Select Case PipeType
  Case 1
    If PipeSize <= 8 Then Roughness = 0.015
    If PipeSize > 8 And PipeSize <= 12 Then Roughness = 0.017
    If PipeSize > 12 Then Roughness = 0.02
  Case 4
    Roughness = 0.011
 Case Else
    If PipeSize <= 8 Then Roughness = 0.015
    If PipeSize > 8 And PipeSize <= 12 Then Roughness = 0.017
    If PipeSize > 12 Then Roughness = 0.02
End Select
End Function
 Function CalculateFlow(TileDiameter, TileSlope, ManningN)
 Pi = 4 * Atn(1)
 TileD = TileDiameter / 12
 Area = Pi / 4 * TileD ^ 2
 HR = TileD / 4
 CalculateFlow = 1.49 / ManningN * Area * HR ^ (2 / 3) * (TileSlope / 100) ^ 0.5
 End Function

'==========================================================================
' ONLINE SOIL DATA
'   1. USDA-NRCS Soil Data Access (SSURGO): the dominant soil component at
'      the site latitude/longitude, or a soil chosen from the state's list
'      on the Soils sheet (its largest component in the county, else the state).
'   2. Horizons -> at most 5 DRAINMOD layers, van Genuchten water retention
'      from Rosetta texture-class averages (as the drainmod_soi QGIS plugin
'      does by default) -> DRAINMOD .soi file.
'   3. DRAINMOD soil preparation (port of the soil utility, checked against
'      its Drummer output): .MIS (water characteristic), .SIN (drained
'      volume, upflux and Green-Ampt tables), .WDV (drained volume by layer).
'   4. Up to 5 lateral-conductivity layers and the impermeable-layer depth
'      for the .gen file (stored on DMData).
'==========================================================================

'---------------------------------------------------------------- JSON ----
Private Function JsonEscape(ByVal s As String) As String
    s = Replace(s, "\", "\\")
    s = Replace(s, """", "\""")
    s = Replace(s, vbCr, " ")
    s = Replace(s, vbLf, " ")
    s = Replace(s, vbTab, " ")
    JsonEscape = s
End Function

Private Sub JsonSkipWs(ByRef s As String, ByRef p As Long)
    Do While p <= Len(s)
        Select Case Mid$(s, p, 1)
            Case " ", vbTab, vbCr, vbLf
                p = p + 1
            Case Else
                Exit Do
        End Select
    Loop
End Sub

Private Function JsonString(ByRef s As String, ByRef p As Long) As String
    ' p at the opening quote; returns the string, p after the closing quote
    Dim c As String, out As String
    p = p + 1
    Do While p <= Len(s)
        c = Mid$(s, p, 1)
        If c = """" Then
            p = p + 1
            JsonString = out
            Exit Function
        ElseIf c = "\" Then
            p = p + 1
            c = Mid$(s, p, 1)
            Select Case c
                Case "n": out = out & vbLf
                Case "t": out = out & vbTab
                Case "r": out = out & vbCr
                Case "b", "f": out = out & " "
                Case "u"
                    out = out & ChrW(CLng("&H" & Mid$(s, p + 1, 4)))
                    p = p + 4
                Case Else: out = out & c
            End Select
            p = p + 1
        Else
            out = out & c
            p = p + 1
        End If
    Loop
    JsonString = out
End Function

' Parse an SDA "JSON+COLUMNNAME" reply: {"Table":[[col,...],[v,...],...]}
' Returns a Collection of Scripting.Dictionary (column name -> value text;
' missing values are "").
Private Function ParseSdaRows(ByVal s As String) As Collection
    Dim rows As New Collection, p As Long, c As String, rec As Collection
    Dim header As Collection, d As Object, i As Long, first As Boolean, tok As String, q As Long
    Set ParseSdaRows = rows
    p = InStr(1, s, """Table""")
    If p = 0 Then Exit Function
    p = InStr(p, s, "[")
    If p = 0 Then Exit Function
    p = p + 1
    first = True
    Do
        JsonSkipWs s, p
        If p > Len(s) Then Exit Do
        c = Mid$(s, p, 1)
        If c = "," Then
            p = p + 1
            JsonSkipWs s, p
            c = Mid$(s, p, 1)
        End If
        If c <> "[" Then Exit Do
        p = p + 1
        Set rec = New Collection
        Do
            JsonSkipWs s, p
            If p > Len(s) Then Exit Do
            c = Mid$(s, p, 1)
            If c = "]" Then
                p = p + 1
                Exit Do
            End If
            If c = "," Then
                p = p + 1
                JsonSkipWs s, p
                c = Mid$(s, p, 1)
            End If
            If c = """" Then
                rec.Add JsonString(s, p)
            Else
                q = p
                Do While q <= Len(s)
                    If Mid$(s, q, 1) = "," Or Mid$(s, q, 1) = "]" Then Exit Do
                    q = q + 1
                Loop
                tok = Trim$(Mid$(s, p, q - p))
                If tok = "null" Then tok = ""
                rec.Add tok
                p = q
            End If
        Loop
        If first Then
            Set header = rec
            first = False
        Else
            Set d = CreateObject("Scripting.Dictionary")
            d.CompareMode = 1
            For i = 1 To header.Count
                If i <= rec.Count Then d(header(i)) = rec(i) Else d(header(i)) = ""
            Next i
            rows.Add d
        End If
    Loop
End Function

Private Function SdaQuery(ByVal sql As String) As Collection
    Dim body As String
    body = "{""query"":""" & JsonEscape(sql) & """,""format"":""JSON+COLUMNNAME""}"
    Set SdaQuery = ParseSdaRows(HttpPostJson(SDA_URL, body))
End Function

Private Function NumOrNA(ByVal v As Variant) As Double
    If IsNull(v) Or IsEmpty(v) Then
        NumOrNA = NA
    ElseIf Trim$(CStr(v)) = "" Then
        NumOrNA = NA
    Else
        NumOrNA = Val(CStr(v))
    End If
End Function

Private Function SqlText(ByVal s As String) As String
    SqlText = Replace(s, "'", "''")
End Function

'------------------------------------------------------------ SSURGO -----
Private Function SdaMapunitAt(ByVal lon As Double, ByVal lat As Double) As Object
    Dim r As Collection
    Set r = SdaQuery("SELECT mu.mukey, mu.muname, mu.musym, l.areasymbol FROM mapunit mu " & _
        "INNER JOIN legend l ON l.lkey = mu.lkey WHERE mu.mukey IN (SELECT * FROM " & _
        "SDA_Get_Mukey_from_intersection_with_WktWgs84('point(" & NumStr(lon, 7) & " " & NumStr(lat, 7) & ")'))")
    If r.Count = 0 Then Set SdaMapunitAt = Nothing Else Set SdaMapunitAt = r(1)
End Function

Private Function SdaDefaultComponent(ByVal mukey As String) As Object
    Dim r As Collection, c As Object
    Set r = SdaQuery("SELECT cokey, compname, comppct_r, majcompflag, compkind FROM component " & _
        "WHERE mukey = '" & SqlText(mukey) & "' ORDER BY comppct_r DESC, majcompflag DESC")
    If r.Count = 0 Then Set SdaDefaultComponent = Nothing: Exit Function
    For Each c In r
        If c("majcompflag") = "Yes" And LCase$(c("compkind")) <> "miscellaneous area" Then
            Set SdaDefaultComponent = c
            Exit Function
        End If
    Next c
    Set SdaDefaultComponent = r(1)
End Function

' Representative component for a named soil series: the largest major
' component with that name (and horizon texture data) in the county's soil
' survey area; if the county has none, the largest one in the state.
' scope returns "county" or "state".
Private Function SdaSeriesComponent(ByVal series As String, ByVal county As String, ByVal stateName As String, _
        ByRef scope As String) As Object
    Dim r As Collection, where As String, names As Variant, nm As Variant, k As Integer
    Dim stateAbbr As String, stateLong As String
    stateAbbr = StateAbbrev(stateName)
    stateLong = Replace(stateName, "_", " ")
    county = Replace(Trim$(county), "_", " ")
    names = Array(Trim$(series), Split(Trim$(series) & " ", " ")(0))
    For k = 1 To 2
        If k = 1 And (county = "" Or stateAbbr = "") Then GoTo NextScope
        For Each nm In names
            where = "c.compname = '" & SqlText(CStr(nm)) & "' AND c.majcompflag = 'Yes'"
            If k = 1 Then
                where = where & " AND l.areasymbol LIKE '" & stateAbbr & "%' AND l.areaname LIKE '" & _
                        SqlText(county) & " %" & SqlText(stateLong) & "%'"
            ElseIf stateAbbr <> "" Then
                where = where & " AND l.areasymbol LIKE '" & stateAbbr & "%'"
            End If
            Set r = SdaQuery("SELECT TOP 1 c.cokey, c.compname, c.comppct_r, mu.mukey, mu.muname, l.areasymbol, l.areaname " & _
                "FROM component c INNER JOIN mapunit mu ON mu.mukey = c.mukey INNER JOIN legend l ON l.lkey = mu.lkey " & _
                "WHERE " & where & " AND EXISTS (SELECT 1 FROM chorizon ch WHERE ch.cokey = c.cokey " & _
                "AND ch.sandtotal_r IS NOT NULL) ORDER BY c.comppct_r DESC, c.cokey")
            If r.Count > 0 Then
                Set SdaSeriesComponent = r(1)
                If k = 1 Then scope = "county" Else scope = "state"
                Exit Function
            End If
        Next nm
NextScope:
    Next k
    Set SdaSeriesComponent = Nothing
End Function

Private Function SdaHorizons(ByVal cokey As String) As Collection
    Set SdaHorizons = SdaQuery("SELECT ch.chkey, ch.hzname, ch.hzdept_r, ch.hzdepb_r, " & _
        "ch.sandtotal_r, ch.silttotal_r, ch.claytotal_r, ch.dbthirdbar_r, ch.ksat_r, " & _
        "(SELECT TOP 1 tg.texdesc FROM chtexturegrp tg WHERE tg.chkey = ch.chkey AND tg.rvindicator = 'Yes') AS texdesc " & _
        "FROM chorizon ch WHERE ch.cokey = '" & SqlText(cokey) & "' ORDER BY ch.hzdept_r")
End Function

Private Function StateAbbrev(ByVal st As String) As String
    Select Case st
        Case "Illinois": StateAbbrev = "IL"
        Case "Indiana": StateAbbrev = "IN"
        Case "Iowa": StateAbbrev = "IA"
        Case "Michigan": StateAbbrev = "MI"
        Case "Minnesota": StateAbbrev = "MN"
        Case "Missouri": StateAbbrev = "MO"
        Case "North_Dakota": StateAbbrev = "ND"
        Case "Ohio": StateAbbrev = "OH"
        Case "South_Dakota": StateAbbrev = "SD"
        Case "Wisconsin": StateAbbrev = "WI"
        Case Else: StateAbbrev = ""
    End Select
End Function

'------------------------------------------------------------ texture ----
Private Function TextureClass(ByVal sand As Double, ByVal silt As Double, ByVal clay As Double) As String
    Dim t As Double
    t = sand + silt + clay
    If t <= 0 Then TextureClass = "loam": Exit Function
    sand = 100 * sand / t: silt = 100 * silt / t: clay = 100 * clay / t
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

Private Function HasAnyWord(ByVal t As String, ByVal words As Variant) As Boolean
    Dim w As Variant
    t = LCase$(t)
    For Each w In words
        If InStr(t, w) > 0 Then HasAnyWord = True: Exit Function
    Next w
End Function

Private Function NonMineralWords() As Variant
    NonMineralWords = Array("bedrock", "muck", "peat", "material", "water", "cemented", "indurated", _
        "fragmental", "duripan", "petrocalcic", "ortstein", "variable", "unknown")
End Function

Private Function BedrockWords() As Variant
    BedrockWords = Array("bedrock", "cemented", "indurated", "duripan", "petrocalcic", "ortstein")
End Function

Private Function ClassFromTexdesc(ByVal texdesc As String) As String
    Dim t As String, cls As Variant
    ClassFromTexdesc = ""
    If Trim$(texdesc) = "" Then Exit Function
    t = LCase$(texdesc)
    If HasAnyWord(t, NonMineralWords()) Then Exit Function
    t = Trim$(Split(t, ",")(0))
    t = Replace(t, "very fine ", ""): t = Replace(t, "fine ", "")
    t = Replace(t, "very coarse ", ""): t = Replace(t, "coarse ", "")
    For Each cls In Array("sandy clay loam", "silty clay loam", "loamy sand", "sandy loam", "silt loam", _
            "sandy clay", "silty clay", "clay loam", "sand", "loam", "silt", "clay")
        If Right$(t, Len(cls)) = cls Then ClassFromTexdesc = cls: Exit Function
    Next cls
End Function

Private Sub ClassCentroid(ByVal cls As String, ByRef s As Double, ByRef si As Double, ByRef c As Double)
    Select Case cls
        Case "sand": s = 92: si = 5: c = 3
        Case "loamy sand": s = 82: si = 12: c = 6
        Case "sandy loam": s = 65: si = 25: c = 10
        Case "loam": s = 40: si = 40: c = 20
        Case "silt loam": s = 20: si = 65: c = 15
        Case "silt": s = 7: si = 88: c = 5
        Case "sandy clay loam": s = 60: si = 13: c = 27
        Case "clay loam": s = 32: si = 34: c = 34
        Case "silty clay loam": s = 10: si = 56: c = 34
        Case "sandy clay": s = 52: si = 6: c = 42
        Case "silty clay": s = 6: si = 47: c = 47
        Case Else: s = 22: si = 20: c = 58
    End Select
End Sub

' Rosetta class-average van Genuchten parameters (Schaap et al. 2001)
Private Sub RosettaClass(ByVal cls As String, ByRef tr As Double, ByRef ts As Double, ByRef alpha As Double, ByRef nvg As Double, ByRef ksCmHr As Double)
    Dim la As Double, ln As Double, lk As Double
    Select Case cls
        Case "clay": tr = 0.098: ts = 0.459: la = -1.825: ln = 0.098: lk = 1.169
        Case "clay loam": tr = 0.079: ts = 0.442: la = -1.801: ln = 0.151: lk = 0.913
        Case "loam": tr = 0.061: ts = 0.399: la = -1.954: ln = 0.168: lk = 1.081
        Case "loamy sand": tr = 0.049: ts = 0.39: la = -1.459: ln = 0.242: lk = 2.022
        Case "sand": tr = 0.053: ts = 0.375: la = -1.453: ln = 0.502: lk = 2.808
        Case "sandy clay": tr = 0.117: ts = 0.385: la = -1.476: ln = 0.082: lk = 1.055
        Case "sandy clay loam": tr = 0.063: ts = 0.384: la = -1.676: ln = 0.124: lk = 1.12
        Case "sandy loam": tr = 0.039: ts = 0.387: la = -1.574: ln = 0.161: lk = 1.583
        Case "silt": tr = 0.05: ts = 0.489: la = -2.182: ln = 0.225: lk = 1.641
        Case "silt loam": tr = 0.065: ts = 0.439: la = -2.296: ln = 0.221: lk = 1.261
        Case "silty clay": tr = 0.111: ts = 0.481: la = -1.79: ln = 0.121: lk = 0.983
        Case Else: tr = 0.09: ts = 0.482: la = -2.076: ln = 0.182: lk = 1.065   ' silty clay loam
    End Select
    alpha = 10 ^ la: nvg = 10 ^ ln: ksCmHr = 10 ^ lk / 24#
End Sub

Private Function VGTheta(ByVal tr As Double, ByVal ts As Double, ByVal alpha As Double, ByVal nvg As Double, ByVal h As Double) As Double
    If h <= 0 Then VGTheta = ts: Exit Function
    VGTheta = tr + (ts - tr) * (1 + (alpha * h) ^ nvg) ^ (-(1 - 1 / nvg))
End Function

'------------------------------------------------- horizons -> layers ----
Private Function MakeLayer(ByVal top As Double, ByVal bot As Double, ByVal s As Double, ByVal si As Double, ByVal c As Double, _
        ByVal ks As Double, ByVal db As Double, ByVal nm As String) As SLayer
    Dim L As SLayer
    L.top = top: L.bot = bot: L.sand = s: L.silt = si: L.clay = c
    L.ks = ks: L.db = db: L.nm = nm
    L.tex = TextureClass(s, si, c)
    MakeLayer = L
End Function

Private Function IsBedrockHz(ByVal hzname As String, ByVal texdesc As String) As Boolean
    Dim nm As String
    nm = UCase$(Trim$(hzname))
    Do While Len(nm) > 0 And Left$(nm, 1) Like "#"
        nm = Mid$(nm, 2)
    Loop
    IsBedrockHz = (Left$(nm, 1) = "R") Or (Left$(nm, 2) = "CR") Or HasAnyWord(texdesc, BedrockWords())
End Function

' SSURGO horizons -> cleaned layers (sorted, gaps closed, bedrock removed,
' horizons without texture folded into the nearest mineral layer)
Private Function CleanHorizons(ByVal hz As Collection, ByRef L() As SLayer, ByRef warn As String) As Integer
    Dim n As Long, i As Long, j As Long, idx() As Long, tmp As Long, h As Object
    Dim tops() As Double, nL As Integer, s As Double, si As Double, c As Double, cls As String
    Dim pend() As Long, nP As Integer, best As Integer, bd As Double, dd As Double, ok() As Boolean
    Dim kept As Long, ks As Double, tmpL As SLayer

    n = hz.Count
    If n = 0 Then Err.Raise vbObjectError + 560, "Soil", "This soil component has no horizon data in SSURGO."
    ReDim idx(1 To n): ReDim tops(1 To n): ReDim ok(1 To n)
    For i = 1 To n
        idx(i) = i
        tops(i) = NumOrNA(hz(i)("hzdept_r"))
        ok(i) = tops(i) <> NA And NumOrNA(hz(i)("hzdepb_r")) <> NA
        If ok(i) Then ok(i) = NumOrNA(hz(i)("hzdepb_r")) > tops(i)
    Next i
    For i = 2 To n
        tmp = idx(i): j = i - 1
        Do While j >= 1
            If tops(idx(j)) <= tops(tmp) Then Exit Do
            idx(j + 1) = idx(j): j = j - 1
        Loop
        idx(j + 1) = tmp
    Next i

    ReDim L(1 To n): ReDim pend(1 To n)
    nL = 0: nP = 0: kept = 0
    For i = 1 To n
        Set h = hz(idx(i))
        If ok(idx(i)) Then
            If IsBedrockHz(h("hzname"), h("texdesc")) And kept > 0 Then
                warn = warn & "Profile truncated at " & h("hzdept_r") & " cm: horizon " & h("hzname") & " (" & h("texdesc") & ") is bedrock/cemented. "
                Exit For
            End If
            kept = kept + 1
            s = NumOrNA(h("sandtotal_r")): si = NumOrNA(h("silttotal_r")): c = NumOrNA(h("claytotal_r"))
            ks = NumOrNA(h("ksat_r"))
            If ks <> NA Then ks = ks * 0.36            ' micrometres/s -> cm/hr
            If s = NA Or c = NA Or (IIf(s = NA, 0, s) + IIf(si = NA, 0, si) + IIf(c = NA, 0, c)) <= 0 Then
                cls = ClassFromTexdesc(h("texdesc"))
                If cls <> "" Then
                    ClassCentroid cls, s, si, c
                Else
                    nP = nP + 1: pend(nP) = idx(i)
                    GoTo NextHz
                End If
            ElseIf si = NA Then
                si = 100 - s - c
                If si < 0 Then si = 0
            End If
            nL = nL + 1
            L(nL) = MakeLayer(tops(idx(i)), NumOrNA(h("hzdepb_r")), s, si, c, ks, NumOrNA(h("dbthirdbar_r")), h("hzname"))
        End If
NextHz:
    Next i
    If nL = 0 Then Err.Raise vbObjectError + 561, "Soil", "No horizon in this soil has mineral texture data (organic or bedrock soil?)."

    ' fold horizons without texture data into the nearest layer
    For j = 1 To nP
        Set h = hz(pend(j))
        best = 1: bd = 1E+30
        For i = 1 To nL
            dd = Abs(L(i).top - NumOrNA(h("hzdepb_r")))
            If Abs(L(i).bot - NumOrNA(h("hzdept_r"))) < dd Then dd = Abs(L(i).bot - NumOrNA(h("hzdept_r")))
            If dd < bd Then bd = dd: best = i
        Next i
        warn = warn & "Horizon " & h("hzname") & " has no mineral texture data; given the properties of the adjacent horizon. "
        If NumOrNA(h("hzdept_r")) < L(best).top Then L(best).top = NumOrNA(h("hzdept_r"))
        If NumOrNA(h("hzdepb_r")) > L(best).bot Then L(best).bot = NumOrNA(h("hzdepb_r"))
        L(best).nm = L(best).nm & "+" & h("hzname")
    Next j

    ' sort by top, start at the surface, close gaps
    For i = 2 To nL
        tmpL = L(i): j = i - 1
        Do While j >= 1
            If L(j).top <= tmpL.top Then Exit Do
            L(j + 1) = L(j): j = j - 1
        Loop
        L(j + 1) = tmpL
    Next i
    L(1).top = 0
    For i = 2 To nL
        If Abs(L(i).top - L(i - 1).bot) > 0.000001 Then L(i).top = L(i - 1).bot
    Next i
    j = 0
    For i = 1 To nL
        If L(i).bot - L(i).top > 0 Then j = j + 1: L(j) = L(i)
    Next i
    CleanHorizons = j
End Function

Private Function WAvg(ByVal x As Double, ByVal y As Double, ByVal ta As Double, ByVal tb As Double) As Double
    If x = NA And y = NA Then
        WAvg = NA
    ElseIf x = NA Then
        WAvg = y
    ElseIf y = NA Then
        WAvg = x
    Else
        WAvg = (x * ta + y * tb) / (ta + tb)
    End If
End Function

Private Function MergeLayers(a As SLayer, b As SLayer) As SLayer
    Dim ta As Double, tb As Double
    ta = a.bot - a.top: tb = b.bot - b.top
    MergeLayers = MakeLayer(a.top, b.bot, WAvg(a.sand, b.sand, ta, tb), WAvg(a.silt, b.silt, ta, tb), _
        WAvg(a.clay, b.clay, ta, tb), WAvg(a.ks, b.ks, ta, tb), WAvg(a.db, b.db, ta, tb), a.nm & "+" & b.nm)
End Function

Private Function Dissim(a As SLayer, b As SLayer) As Double
    Dim dtex As Double, dk As Double
    dtex = Sqr((a.sand - b.sand) ^ 2 + (a.silt - b.silt) ^ 2 + (a.clay - b.clay) ^ 2) / 10#
    dk = 0
    If a.ks > 0 And b.ks > 0 Then dk = Abs(Log(a.ks / b.ks) / Log(10#)) / 0.5
    Dissim = dtex + dk
    If a.tex <> b.tex Then Dissim = Dissim + 0.5
End Function

Private Function MergeScore(a As SLayer, b As SLayer) As Double
    Dim thin As Double
    thin = a.bot - a.top
    If b.bot - b.top < thin Then thin = b.bot - b.top
    MergeScore = Dissim(a, b) * Sqr(thin / 30#)
End Function

Private Sub MergeAt(L() As SLayer, ByRef n As Integer, ByVal k As Integer)
    Dim i As Integer
    L(k) = MergeLayers(L(k), L(k + 1))
    For i = k + 1 To n - 1
        L(i) = L(i + 1)
    Next i
    n = n - 1
End Sub

' merge adjacent layers until there are at most maxL
Private Sub ReduceLayers(L() As SLayer, ByRef n As Integer, ByVal maxL As Integer, ByVal mergeSimilar As Boolean)
    Dim i As Integer, best As Integer, bv As Double, v As Double, changed As Boolean
    If mergeSimilar Then
        changed = True
        Do While changed And n > 1
            changed = False
            best = 1: bv = 1E+30
            For i = 1 To n - 1
                v = Dissim(L(i), L(i + 1))
                If v < bv Then bv = v: best = i
            Next i
            If bv < 0.6 Then
                MergeAt L, n, best
                changed = True
            End If
        Loop
    End If
    Do While n > maxL
        best = 1: bv = 1E+30
        For i = 1 To n - 1
            v = MergeScore(L(i), L(i + 1))
            If v < bv Then bv = v: best = i
        Next i
        MergeAt L, n, best
    Loop
End Sub

'-------------------------------------------------- soil preparation -----
Private Function SpLayerAt(ByVal y As Double) As Integer
    Dim i As Integer
    For i = 1 To spNL
        If y < spBot(i) Then SpLayerAt = i: Exit Function
    Next i
    SpLayerAt = spNL
End Function

' theta at suction h from the layer's water characteristic (linear in h)
Private Function SpTheta(ByVal l As Integer, ByVal h As Double) As Double
    Dim i As Integer
    If h <= spH(l, 1) Then SpTheta = spT(l, 1): Exit Function
    For i = 2 To spNP(l)
        If h <= spH(l, i) Then
            SpTheta = spT(l, i - 1) + (spT(l, i) - spT(l, i - 1)) * (h - spH(l, i - 1)) / (spH(l, i) - spH(l, i - 1))
            Exit Function
        End If
    Next i
    SpTheta = spT(l, spNP(l))
End Function

Private Function SpSuction(ByVal l As Integer, ByVal t As Double) As Double
    Dim i As Integer
    For i = 2 To spNP(l)
        If t <= spT(l, i - 1) And t >= spT(l, i) Then
            If spT(l, i - 1) = spT(l, i) Then
                SpSuction = spH(l, i - 1)
            Else
                SpSuction = spH(l, i - 1) + (spH(l, i) - spH(l, i - 1)) * (spT(l, i - 1) - t) / (spT(l, i - 1) - spT(l, i))
            End If
            Exit Function
        End If
    Next i
    SpSuction = spH(l, spNP(l))
End Function

' Millington-Quirk conductivity table: theta from saturation down in 0.01
' steps, suction at the midpoint of each class, matched to Ks at saturation,
' with the (theta/theta_s)^(4/3) pore-interaction term.
Private Sub SpBuildMQ(ByVal l As Integer)
    Dim ts As Double, tmin As Double, m As Integer, k As Integer, t As Double, i As Integer, j As Integer
    Dim Hm() As Double, S() As Double
    ts = spT(l, 1): tmin = spT(l, spNP(l))
    m = 0
    Do
        t = Round(ts - 0.01 * m, 6)
        If t < tmin - 0.000000001 Then Exit Do
        m = m + 1
        mqT(l, m) = t
        mqH(l, m) = SpSuction(l, t)
        If m >= UBound(mqT, 2) Then Exit Do
    Loop
    If m < 2 Then Err.Raise vbObjectError + 570, "SoilPrep", "Layer " & l & " water characteristic spans less than 0.01 cm3/cm3."
    mqN(l) = m
    ReDim Hm(1 To m): ReDim S(1 To m)
    For j = 2 To m
        Hm(j) = (mqH(l, j - 1) + mqH(l, j)) / 2
    Next j
    For i = 1 To m
        S(i) = 0
        For j = i + 1 To m
            S(i) = S(i) + (2 * (j - i) - 1) / (Hm(j) ^ 2)
        Next j
    Next i
    For i = 1 To m
        mqK(l, i) = spKs(l) * S(i) / S(1) * (mqT(l, i) / ts) ^ (4# / 3#)
    Next i
    mqK(l, m) = mqK(l, m - 1)
End Sub

Private Function SpSav(ByVal l As Integer) As Double
    Dim i As Integer, s As Double
    For i = 2 To mqN(l)
        s = s + (mqK(l, i - 1) + mqK(l, i)) / 2 / spKs(l) * (mqH(l, i) - mqH(l, i - 1))
    Next i
    SpSav = s
End Function

Private Function SpThetaMQ(ByVal l As Integer, ByVal h As Double) As Double
    Dim i As Integer
    If h <= 0 Then SpThetaMQ = mqT(l, 1): Exit Function
    For i = 2 To mqN(l)
        If h <= mqH(l, i) Then
            SpThetaMQ = mqT(l, i - 1) + (mqT(l, i) - mqT(l, i - 1)) * (h - mqH(l, i - 1)) / (mqH(l, i) - mqH(l, i - 1))
            Exit Function
        End If
    Next i
    SpThetaMQ = mqT(l, mqN(l))
End Function

Private Function SpLogK(ByVal l As Integer, ByVal h As Double) As Double
    Dim i As Integer, f As Double
    If h <= 0 Then SpLogK = mqK(l, 1): Exit Function
    For i = 2 To mqN(l)
        If h <= mqH(l, i) Then
            f = (h - mqH(l, i - 1)) / (mqH(l, i) - mqH(l, i - 1))
            SpLogK = Exp(Log(mqK(l, i - 1)) + f * (Log(mqK(l, i)) - Log(mqK(l, i - 1))))
            Exit Function
        End If
    Next i
    SpLogK = mqK(l, mqN(l))
End Function

' distance (cm) below the root zone at which a water table supplies upward
' flux q (cm/hr) with suction hroot at the bottom of the root zone
Private Function SpUpDistance(ByVal q As Double, ByVal root As Double, ByVal hroot As Double) As Double
    Dim z As Double, h As Double, li As Integer, bot As Double, np As Integer, j As Integer, i As Integer
    Dim ph(1 To 260) As Double, pk(1 To 260) As Double, dzs As Double, fr As Double, crossed As Boolean
    z = root: h = hroot: li = SpLayerAt(z)
    Do
        If li < spNL Then bot = spBot(li) Else bot = 1E+30
        np = 1: ph(1) = h: pk(1) = SpLogK(li, h)
        For i = mqN(li) To 1 Step -1
            If mqH(li, i) < h Then np = np + 1: ph(np) = mqH(li, i): pk(np) = mqK(li, i)
        Next i
        crossed = False
        For j = 1 To np - 1
            dzs = (ph(j) - ph(j + 1)) * (1 / (1 + q / pk(j)) + 1 / (1 + q / pk(j + 1))) / 2
            If dzs > 0 And z + dzs >= bot Then
                fr = (bot - z) / dzs
                h = ph(j) - fr * (ph(j) - ph(j + 1))
                z = bot: li = li + 1: crossed = True
                Exit For
            End If
            z = z + dzs
        Next j
        If Not crossed Then SpUpDistance = z - root: Exit Function
    Loop
End Function

' drained volume (cm) for a water table at depth d: hydrostatic profile,
' 1-cm slices, single-precision sum as in the DRAINMOD utility
Private Function SpVolume(ByVal d As Double) As Single
    Dim v As Single, y As Double, y2 As Double, l As Integer, ts As Double
    y = 0
    Do While y < d - 0.000000001
        y2 = y + 1: If y2 > d Then y2 = d
        l = SpLayerAt((y + y2) / 2)
        ts = spT(l, 1)
        v = v + CSng((y2 - y) * ((ts - SpTheta(l, d - y)) + (ts - SpTheta(l, d - y2))) / 2)
        y = y2
    Loop
    SpVolume = v
End Function

Private Function SpVolumeHomog(ByVal l As Integer, ByVal d As Long) As Single
    Dim v As Single, k As Long, ts As Double
    ts = spT(l, 1)
    For k = 0 To d - 1
        v = v + CSng(((ts - SpTheta(l, k)) + (ts - SpTheta(l, k + 1))) / 2)
    Next k
    SpVolumeHomog = v
End Function

' Write the .SIN, .MIS and .WDV files from the soil-prep arrays
Private Sub SpWriteFiles(ByVal soilName As String, ByVal maxRoot As Double, ByVal avgRoot As Double, _
        ByVal sinPath As String, ByVal misPath As String, ByVal wdvPath As String)
    Dim volD As Variant, gaD As Variant, upQ As Variant, f As Integer, l As Integer, i As Integer, k As Long
    Dim upDist(0 To 20) As Double, d As Double, q As Double, top As Double, th As Double, w As Double
    Dim ksw As Double, a As Double, m As Double, ln As String, v As Single

    volD = Array(0, 3, 6, 9, 12, 15, 20, 25, 30, 35, 40, 45, 60, 75, 90, 120, 150, 200, 500, 1000)
    gaD = Array(0, 10, 20, 40, 60, 80, 100, 150, 200, 1000)
    upQ = Array(0.5, 0.2, 0.15, 0.1, 0.075, 0.05, 0.025, 0.02, 0.015, 0.012, 0.01, 0.0075, 0.005, 0.004, _
        0.003, 0.002, 0.001, 0.0008, 0.0006, 0.0004, 0.0002)
    For l = 1 To spNL
        SpBuildMQ l
    Next l
    For i = 0 To 20
        upDist(i) = SpUpDistance(CDbl(upQ(i)), avgRoot, 1000#)
    Next i

    ' ---- .SIN
    f = FreeFile
    Open sinPath For Output As #f
    Print #f, Left$(soilName & Space$(80), 80)
    Print #f, RJ(spNP(1), 2) & RJ(UBound(volD) + 1, 2)
    For i = 1 To spNP(1)
        Print #f, FmtF(spT(1, i), 10, 3) & RJ(-CLng(spH(1, i)), 9) & "."
    Next i
    For k = 0 To UBound(volD)
        d = volD(k)
        v = SpVolume(d)
        If v > 100 Then v = 100
        If d >= 1000 Then
            q = 0
        ElseIf d <= upDist(0) Then
            q = upQ(0)
        Else
            q = 0
            For i = 1 To 20
                If d <= upDist(i) Then
                    q = Exp(Log(upQ(i - 1)) + (d - upDist(i - 1)) / (upDist(i) - upDist(i - 1)) * (Log(upQ(i)) - Log(upQ(i - 1))))
                    Exit For
                End If
            Next i
        End If
        Print #f, FmtF(d, 10, 1) & FmtF(CDbl(v), 10, 3) & FmtF(q, 10, 4)
    Next k
    Print #f, CStr(UBound(gaD) + 1)
    ' Green-Ampt: thickness-weighted over the layers in the top maxRoot cm
    w = 0: ksw = 0: top = 0
    For l = 1 To spNL
        th = spBot(l): If th > maxRoot Then th = maxRoot
        th = th - top: top = spBot(l)
        If th > 0 Then w = w + th: ksw = ksw + th * Round(spKs(l), 3)
    Next l
    If w <= 0 Then w = 1: ksw = Round(spKs(1), 3)
    For k = 0 To UBound(gaD)
        d = gaD(k): a = 0: top = 0
        For l = 1 To spNL
            th = spBot(l): If th > maxRoot Then th = maxRoot
            th = th - top: top = spBot(l)
            If th > 0 Then
                If d <= 100 Then m = mqT(l, 1) - SpThetaMQ(l, d) Else m = mqT(l, 1) - mqT(l, mqN(l))
                a = a + th * Round(spKs(l), 3) * SpSav(l) * m
            End If
        Next l
        Print #f, FmtF(d, 10, 1) & FmtF(a / w, 10, 2) & FmtF(ksw / w, 10, 2)
    Next k
    Print #f, ""
    Close #f

    ' ---- .MIS
    f = FreeFile
    Open misPath For Output As #f
    Print #f, RJ(spNL, 4)
    top = 0
    For l = 1 To spNL
        Print #f, " *TOP AND BOTTOM OF LAYER"
        Print #f, FmtF(top, 8, 1) & FmtF(spBot(l), 8, 1)
        Print #f, " *NUMBER OF POINTS IN LAYER"
        Print #f, RJ(spNP(l), 4)
        For i = 1 To spNP(l)
            Print #f, FmtF(spT(l, i), 7, 3) & FmtF(spH(l, i), 12, 1)
        Next i
        top = spBot(l)
    Next l
    Close #f

    ' ---- .WDV
    f = FreeFile
    Open wdvPath For Output As #f
    Print #f, "*NLAYER"
    Print #f, RJ(spNL, 3)
    top = 0
    For l = 1 To spNL
        Print #f, "*TLAYER BLAYER NPTS"
        Print #f, FmtF(top, 7, 1) & FmtF(spBot(l), 8, 1) & RJ(201, 5)
        Print #f, "*WATER TABLE  VOLUME DRAINED"
        For k = 0 To 200
            Print #f, RJ(k, 8) & FmtF(CDbl(SpVolumeHomog(l, k)), 14, 5)
        Next k
        top = spBot(l)
    Next l
    Close #f
End Sub

'------------------------------------------------- main entry: soil ------
' Finds the soil (SSURGO: the soil chosen from the state's soil list, or the
' dominant component at the site), writes .soi/.SIN/.MIS/.WDV under
' <DRAINMOD folder>\online\soils\, and stores on DMData: file paths, the
' impermeable-layer depth and five lateral-conductivity layers.  Results are
' reused while the site, soil choice and root depths are unchanged.
Public Function BuildOnlineSoil(Optional ByVal forceRefresh As Boolean = False) As String
    Dim lat As Double, lon As Double, mode As String, series As String, stateName As String, key As String
    Dim mu As Object, comp As Object, hz As Collection, warn As String, cokey As String, compname As String
    Dim L() As SLayer, nAll As Integer, A() As SLayer, nLa As Integer, B() As SLayer, nLb As Integer
    Dim i As Integer, j As Integer, cls As String, tr As Double, ts As Double, al As Double, nv As Double, ksc As Double
    Dim suct As Variant, folder As String, baseP As String, soiP As String, sinP As String, misP As String, wdvP As String
    Dim f As Integer, maxRoot As Double, avgRoot As Double, rootLayer As Integer, soilName As String, tex As String
    Dim h As Object, desc As String, area As String, pct As String, dmd As Worksheet, kb() As Double, kk() As Double
    Dim nk As Integer, thick As Double, impDepth As Double, prevB As Double, county As String, scope As String

    Set dmd = Sheets("DMData")
    GetSite lat, lon
    stateName = Sheets("New Flow File").Range("StateName")
    series = SoilChoice()        ' "" = SSURGO at the site
    maxRoot = Val(Sheets("New Flow File").Range("MaxRoot").Value): If maxRoot <= 0 Then maxRoot = 45
    avgRoot = Val(Sheets("New Flow File").Range("AvgRoot").Value): If avgRoot <= 0 Then avgRoot = 30
    If avgRoot > maxRoot Then avgRoot = maxRoot
    If series <> "" Then
        mode = "list"
        county = Trim$(CStr(Sheets("DMData").Range("CountyName").Value))
        key = "list|" & stateName & "|" & county & "|" & series
    Else
        mode = "point"
        key = "point|" & NumStr(lat, 5) & "|" & NumStr(lon, 5)
    End If
    key = key & "|" & maxRoot & "|" & avgRoot

    If Not forceRefresh And Not RefreshRequested() And dmd.Range("SoilKey").Value = key Then
        If FileHasData(CStr(dmd.Range("SinPath").Value)) And FileHasData(CStr(dmd.Range("MisPath").Value)) Then
            BuildOnlineSoil = CStr(dmd.Range("OnlineSoilName").Value)
            Exit Function
        End If
    End If

    Application.StatusBar = "Querying USDA Soil Data Access (SSURGO) ..."
    DoEvents
    If mode = "point" Then
        Set mu = SdaMapunitAt(lon, lat)
        If mu Is Nothing Then Err.Raise vbObjectError + 562, "Soil", "No SSURGO map unit at " & NumStr(lat, 5) & ", " & NumStr(lon, 5) & "."
        Set comp = SdaDefaultComponent(mu("mukey"))
        If comp Is Nothing Then Err.Raise vbObjectError + 563, "Soil", "SSURGO map unit " & mu("mukey") & " has no components."
        area = mu("areasymbol") & ", map unit " & mu("mukey") & " " & mu("muname")
    Else
        If series = "" Then Err.Raise vbObjectError + 565, "Soil", "Choose a soil in the Soil box on the New Flow File sheet."
        Set comp = SdaSeriesComponent(series, county, stateName, scope)
        If comp Is Nothing Then Err.Raise vbObjectError + 564, "Soil", "No SSURGO soil named '" & series & "' was found in " & _
            Replace(county, "_", " ") & " County or elsewhere in " & Replace(stateName, "_", " ") & "."
        area = comp("areaname") & " (" & comp("areasymbol") & "), map unit " & comp("mukey") & " " & comp("muname")
        If scope = "state" Then warn = warn & series & " is not mapped in " & Replace(county, "_", " ") & _
            " County; used the largest " & series & " component in " & Replace(stateName, "_", " ") & ". "
    End If
    cokey = comp("cokey"): compname = comp("compname"): pct = comp("comppct_r")
    Set hz = SdaHorizons(cokey)

    nAll = CleanHorizons(hz, L, warn)
    ' layers for the water characteristic (.soi): merge near-identical, max 5
    ReDim A(1 To nAll): ReDim B(1 To nAll)
    For i = 1 To nAll
        A(i) = L(i): B(i) = L(i)
    Next i
    nLa = nAll: nLb = nAll
    ReduceLayers A, nLa, 5, True
    ' layers for lateral conductivity (.gen): keep up to 5 horizons
    ReduceLayers B, nLb, 5, False

    ' soil name: component + first mineral surface texture
    soilName = compname
    For Each h In hz
        tex = Trim$(h("texdesc"))
        If tex <> "" And Not HasAnyWord(tex, NonMineralWords()) Then soilName = compname & " " & LCase$(tex): Exit For
    Next h

    ' van Genuchten (Rosetta class averages) -> .soi values
    suct = Array(0, 20, 40, 60, 80, 100, 150, 200, 250, 330, 500, 1000, 2500, 5000, 10000, 15000)
    spNL = nLa
    ReDim spBot(1 To nLa): ReDim spKs(1 To nLa): ReDim spNP(1 To nLa)
    ReDim spT(1 To nLa, 1 To 16): ReDim spH(1 To nLa, 1 To 16)
    ReDim mqN(1 To nLa): ReDim mqT(1 To nLa, 1 To 200): ReDim mqH(1 To nLa, 1 To 200): ReDim mqK(1 To nLa, 1 To 200)
    For i = 1 To nLa
        RosettaClass A(i).tex, tr, ts, al, nv, ksc
        If A(i).ks = NA Then
            A(i).ks = ksc
            warn = warn & "Layer " & i & " has no SSURGO Ksat; used the texture-class value. "
        End If
        If A(i).ks < 0.0001 Then A(i).ks = 0.0001
        spBot(i) = Round(A(i).bot, 1)
        spKs(i) = Round(A(i).ks, 4)
        spNP(i) = 16
        For j = 1 To 16
            spT(i, j) = Round(VGTheta(tr, ts, al, nv, CDbl(suct(j - 1))), 3)
            spH(i, j) = suct(j - 1)
        Next j
    Next i
    rootLayer = SpLayerAt(avgRoot - 0.000001)

    folder = OnlineFolder() & "soils\" & SafeName(compname & "_" & cokey) & "\"
    EnsureFolder folder
    baseP = folder & SafeName(compname)
    soiP = baseP & ".soi": sinP = baseP & ".SIN": misP = baseP & ".MIS": wdvP = baseP & ".WDV"

    f = FreeFile
    Open soiP For Output As #f
    Print #f, Left$(soilName, 80)
    Print #f, RJ(spNL, 2) & RJ(0, 2)
    For i = 1 To spNL
        Print #f, RJ(16, 2) & FmtF(spKs(i), 9, 4) & FmtF(spBot(i), 9, 1)
        For j = 1 To 16
            Print #f, FmtF(spT(i, j), 5, 3) & FmtF(spH(i, j), 8, 1)
        Next j
    Next i
    Print #f, RJ(CLng(maxRoot), 4) & RJ(CLng(avgRoot), 4) & RJ(rootLayer, 4)
    Close #f

    Application.StatusBar = "DRAINMOD soil preparation for " & soilName & " ..."
    DoEvents
    SpWriteFiles soilName, maxRoot, avgRoot, sinP, misP, wdvP

    ' lateral conductivity layers for the .gen file: exactly 5 (split the
    ' thickest layers if SSURGO has fewer than 5 horizons)
    impDepth = Round(B(nLb).bot, 0)
    ReDim kb(1 To 5): ReDim kk(1 To 5)
    nk = nLb
    For i = 1 To nLb
        kb(i) = B(i).bot
        If B(i).ks = NA Then
            RosettaClass B(i).tex, tr, ts, al, nv, ksc
            kk(i) = ksc
        Else
            kk(i) = B(i).ks
        End If
    Next i
    Do While nk < 5
        j = 1: thick = 0
        For i = 1 To nk
            If i = 1 Then prevB = 0 Else prevB = kb(i - 1)
            If kb(i) - prevB > thick Then
                thick = kb(i) - prevB
                j = i
            End If
        Next i
        For i = nk To j Step -1
            kb(i + 1) = kb(i): kk(i + 1) = kk(i)
        Next i
        If j = 1 Then prevB = 0 Else prevB = kb(j - 1)
        kb(j) = prevB + thick / 2
        nk = nk + 1
    Loop
    For i = 1 To 5
        dmd.Range("KLayers").Cells(i, 1).Value = Round(kb(i), 0)
        If kk(i) >= 99.5 Then
            dmd.Range("KLayers").Cells(i, 2).Value = Round(kk(i), 0)
        ElseIf kk(i) >= 9.995 Then
            dmd.Range("KLayers").Cells(i, 2).Value = Round(kk(i), 1)
        Else
            dmd.Range("KLayers").Cells(i, 2).Value = Round(kk(i), 2)
        End If
    Next i
    dmd.Range("KLayers").Cells(5, 1).Value = impDepth

    desc = soilName & " (" & pct & "% of " & area & "); " & spNL & " layer(s) to " & spBot(spNL) & " cm"
    If warn <> "" Then desc = desc & ". Notes: " & warn
    dmd.Range("OnlineImpDepth").Value = impDepth
    dmd.Range("OnlineSoilName").Value = compname
    dmd.Range("SoiPath").Value = soiP
    dmd.Range("SinPath").Value = sinP
    dmd.Range("MisPath").Value = misP
    dmd.Range("WdvPath").Value = wdvP
    dmd.Range("SoilKey").Value = key
    Sheets("New Flow File").Range("SoilFileName").Value = compname
    Sheets("New Flow File").Range("SoilFound").Value = desc
    Application.StatusBar = False
    BuildOnlineSoil = compname
End Function

'------------------------------------------------- hydric soils list -----
' Rewrites a state's soil list on the Soils sheet (first column: name, second:
' Rep. Soil, kept where the name was already listed) with every soil series
' rated hydric in SSURGO for that state's soil survey areas (hydricrating =
' Yes), limited to names that occur as a major map unit component with
' horizon data, so the Soil box lookup can find them. Updates the
' <State>Soils name and the Soil box list. Returns the number of soils listed.
Public Function UpdateHydricSoils(ByVal stateName As String, Optional ByVal quiet As Boolean = False) As Long
    Dim abbr As String, r As Collection, d As Object, rng As Range, ws As Worksheet
    Dim oldNames As Object, i As Long, n As Long, nm As String, firstCol As Long, out() As Variant
    Dim kept As Long, dropped As Long, k As Variant, newNames As Object

    abbr = StateAbbrev(stateName)
    If abbr = "" Then Err.Raise vbObjectError + 580, "Soils", "No soil survey state code for " & stateName & "."
    Set ws = Worksheets("Soils")
    Set rng = ws.Range(stateName & "Soils")
    firstCol = rng.Column

    Application.StatusBar = "Getting the hydric soils of " & Replace(stateName, "_", " ") & " from SSURGO (Soil Data Access) ..."
    Set r = SdaQuery("SELECT c.compname, COUNT(DISTINCT mu.mukey) AS nmu FROM legend l " & _
        "INNER JOIN mapunit mu ON mu.lkey = l.lkey INNER JOIN component c ON c.mukey = mu.mukey " & _
        "WHERE l.areasymbol LIKE '" & abbr & "%' AND c.hydricrating = 'Yes' AND c.majcompflag = 'Yes' " & _
        "AND c.compkind <> 'Miscellaneous area' AND EXISTS (SELECT 1 FROM chorizon ch WHERE ch.cokey = c.cokey " & _
        "AND ch.sandtotal_r IS NOT NULL) GROUP BY c.compname ORDER BY c.compname")
    Application.StatusBar = False
    If r.Count = 0 Then Err.Raise vbObjectError + 581, "Soils", "Soil Data Access returned no hydric soils for " & stateName & "."

    ' Rep. Soil of the names already listed
    Set oldNames = CreateObject("Scripting.Dictionary")
    oldNames.CompareMode = vbTextCompare
    For i = 1 To rng.Rows.Count
        nm = Trim$(CStr(rng.Cells(i, 1).Value))
        If nm <> "" And Not oldNames.Exists(nm) Then oldNames(nm) = rng.Cells(i, 2).Value
    Next i

    Set newNames = CreateObject("Scripting.Dictionary")
    newNames.CompareMode = vbTextCompare
    ReDim out(1 To r.Count, 1 To 2)
    For Each d In r
        nm = Trim$(CStr(d("compname")))
        If nm <> "" And Not newNames.Exists(nm) Then
            n = n + 1
            newNames(nm) = True
            out(n, 1) = nm
            If oldNames.Exists(nm) Then
                out(n, 2) = oldNames(nm)
                kept = kept + 1
            Else
                out(n, 2) = ""
            End If
        End If
    Next d
    For Each k In oldNames.Keys
        If Not newNames.Exists(k) Then dropped = dropped + 1
    Next k

    ws.Range(ws.Cells(3, firstCol), ws.Cells(Application.Max(rng.Row + rng.Rows.Count, 3 + n) + 5, firstCol + 1)).ClearContents
    ws.Cells(3, firstCol).Resize(n, 2).Value = out
    ThisWorkbook.Names(stateName & "Soils").RefersTo = "='Soils'!" & ws.Cells(3, firstCol).Resize(n, 2).Address
    ThisWorkbook.Names.Add Name:="HydricList_" & stateName, _
        RefersTo:="=""" & Format$(Date, "yyyy-mm-dd") & ": " & n & " hydric soils from SSURGO"""
    If Trim$(CStr(Sheets("New Flow File").Range("StateName").Value)) = stateName Then SetSoilChoiceList False
    UpdateHydricSoils = n
    If Not quiet Then
        MsgBox "The " & Replace(stateName, "_", " ") & " soil list now has the " & n & " hydric soils in SSURGO " & _
            "(soil series rated hydric that are a major component of a map unit in the state)." & vbLf & vbLf & _
            kept & " were already listed; " & n - kept & " were added; " & dropped & _
            " soils of the old list are not rated hydric and were removed.", vbInformation, "Hydric soils"
    End If
End Function

' Macro (Developer > Macros): update the Illinois soil list with its hydric soils.
Public Sub UpdateIllinoisHydricSoils()
    On Error GoTo Failed
    UpdateHydricSoils "Illinois"
    Exit Sub
Failed:
    Application.StatusBar = False
    MsgBox "Could not get the hydric soils from Soil Data Access:" & vbLf & vbLf & Err.Description, vbExclamation, "Hydric soils"
End Sub

' True once the state's list has been replaced by its SSURGO hydric soils.
Public Function HydricListUpdated(ByVal stateName As String) As Boolean
    Dim nmObj As Object
    On Error Resume Next
    Set nmObj = ThisWorkbook.Names("HydricList_" & stateName)
    HydricListUpdated = Not nmObj Is Nothing
End Function
