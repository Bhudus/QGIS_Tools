Attribute VB_Name = "Sheet4"
Attribute VB_Base = "0{00020820-0000-0000-C000-000000000046}"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = False
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = True
Attribute VB_TemplateDerived = False
Attribute VB_Customizable = True
Attribute VB_Control = "OptionButton4, 25, 1, MSForms, OptionButton"
Attribute VB_Control = "Image1, 23, 2, MSForms, Image"
Attribute VB_Control = "CommandButton4, 21, 3, MSForms, CommandButton"
Attribute VB_Control = "OptionButton3, 20, 4, MSForms, OptionButton"
Attribute VB_Control = "CommandButton3, 14, 5, MSForms, CommandButton"
Attribute VB_Control = "OptionButton2, 13, 6, MSForms, OptionButton"
Attribute VB_Control = "OptionButton1, 12, 7, MSForms, OptionButton"
Attribute VB_Control = "CheckBox1, 5, 8, MSForms, CheckBox"
Attribute VB_Control = "CommandButton2, 4, 9, MSForms, CommandButton"
Attribute VB_Control = "CommandButton1, 3, 10, MSForms, CommandButton"
Attribute VB_Control = "TextBox1, 2, 11, MSForms, TextBox"
Attribute VB_Control = "ComboBox1, 15, 12, MSForms, ComboBox"
Attribute VB_Control = "OptionButton5, 26, 13, MSForms, OptionButton"
Attribute VB_Control = "OptionButton6, 27, 14, MSForms, OptionButton"
Attribute VB_Control = "OptionButton7, 28, 15, MSForms, OptionButton"
Attribute VB_Control = "OptionButton8, 29, 16, MSForms, OptionButton"
Attribute VB_Control = "OptionButton9, 30, 17, MSForms, OptionButton"
Attribute VB_Control = "OptionButton10, 32, 18, MSForms, OptionButton"
Attribute VB_Control = "OptionButton11, 33, 19, MSForms, OptionButton"
Attribute VB_Control = "OptionButton12, 34, 20, MSForms, OptionButton"
Attribute VB_Control = "CommandButton5, 35, 21, MSForms, CommandButton"
Attribute VB_Control = "TextBox2, 36, 22, MSForms, TextBox"

Private Sub CheckBox1_Click()
Dim Removal As Single, InflowMass As Single
If CheckBox1.Value = True Then
    Worksheets("main").Range("ConstantFlowFlag") = 1
    Worksheets("main").Range("FlowrateFlag") = 16
    Worksheets("main").Range("ConstantFlowrate") = 0.05
    Worksheets("main").Range("PercentLR").Font.Color = RGB(146, 208, 80)
    Worksheets("main").Range("PoundsLR").Font.Color = RGB(146, 208, 80)
    
    Worksheets("main").Range("ConstantFlowrate").Font.Color = vbBlue
    Worksheets("main").Range("ConstantFlowTemperature").Font.Color = vbBlue
    Worksheets("main").Range("ConstantFlowout").Font.Color = vbBlue
    Worksheets("main").Range("ConstantPoundsRemoved").Font.Color = vbBlue
    
' (the stoplog table is kept; constant flow uses the Main sheet's stoplog heights)

ClearSettings

Else
    Worksheets("main").Range("ConstantFlowFlag") = 0
    If OptionButton3.Value = True Then Worksheets("main").Range("FlowrateFlag") = 1
    If OptionButton2.Value = True Then Worksheets("main").Range("FlowrateFlag") = 1
    If OptionButton1.Value = True Then Worksheets("main").Range("FlowrateFlag") = 15
    Worksheets("main").Range("PercentLR").Font.Color = vbBlack
    Worksheets("main").Range("PoundsLR").Font.Color = vbBlack
    
    Worksheets("main").Range("ConstantFlowrate").Font.Color = RGB(177, 160, 199)
    Worksheets("main").Range("ConstantFlowTemperature").Font.Color = RGB(177, 160, 199)
    Worksheets("main").Range("ConstantFlowout").Font.Color = RGB(177, 160, 199)
    Worksheets("main").Range("ConstantPoundsRemoved").Font.Color = RGB(177, 160, 199)
    
End If

End Sub


Private Sub ComboBox1_Change()
If OptionButton2.Value = True Or OptionButton3.Value = True Then
Worksheets("Main").Range("FlowrateFlag") = ComboBox1.ListIndex + 1
End If

If OptionButton1.Value = True Then
If ComboBox1.ListIndex = 0 Then _
   Worksheets("Design Flows").Range("PipeIndex") = 1
If ComboBox1.ListIndex = 1 Then _
   Worksheets("Design Flows").Range("PipeIndex") = 4
End If
End Sub




' "Read existing plt & ost files": choose a DRAINMOD daily output file and load it
' (the .ost soil temperature file of the same name is read with it)
Private Sub CommandButton1_Click()
Dim f As Variant
f = Application.GetOpenFilename("DM .plt Files (*.plt), *.plt")
If VarType(f) = vbBoolean Then Exit Sub
LoadPltFile CStr(f)
End Sub

' Loads a DRAINMOD daily output (.plt) file: daily flows (Loads, Plt_File) and
' the annual and monthly maximum daily flows (Daily_Flows). Also called after
' "Generate Daily Flow Files" on the New Flow File sheet.
Public Sub LoadPltFile(ByVal PltFile As String)

Application.Calculation = xlCalculationManual
Dim FlowMonth(13) As Integer, plotp(8) As Single
Dim curDate As Date, firstYear As Long, yi As Long, q As Double, ny As Long, r As Long, c As Integer
Dim aMax(0 To 200, 0 To 12) As Double, outMax() As Variant
Dim text As String, textline As String
TextBox1.text = PltFile
Worksheets("DMData").Range("PltPath").Value = PltFile     ' shown on the Report sheet
Worksheets("Plt_File").Range("a2:m1000000").ClearContents
Worksheets("Loads").Range("a2:b1000000").ClearContents
Worksheets("Daily_Flows").Range("Q5:AC204").ClearContents
ClearSettings
Open PltFile For Input As #1
For n = 1 To 12: FlowMonth(n) = 1: Next n
n = 1
Do Until EOF(1)
On Error GoTo 111
  For iz = 0 To 7
     Input #1, plotp(iz)
  Next iz
  ' with subirrigation DRAINMOD reports water pumped in as negative drainage:
  ' no water reaches the bioreactor on those days
  If plotp(4) < 0 Then plotp(4) = 0
  ' DRAINMOD writes one record per day from January 1 of the first year: count
  ' the days (decoding the year-fraction date loses up to a third of a day)
  If n = 1 Then
     curDate = DateSerial(Int(plotp(0)), 1, 1)
     firstYear = Year(curDate)
  Else
     curDate = curDate + 1
  End If
  iz = Month(curDate)
  FlowMonth(iz) = FlowMonth(iz) + 1
  ' annual and monthly maximum daily flow (in/day) for the design flows
  yi = Year(curDate) - firstYear
  If yi >= 0 And yi <= 200 Then
     q = plotp(4) / 2.54
     If q > aMax(yi, 0) Then aMax(yi, 0) = q
     If q > aMax(yi, iz) Then aMax(yi, iz) = q
     If yi + 1 > ny Then ny = yi + 1
  End If
  
  
  n = n + 1
  
  Worksheets("Loads").Cells(n, 1) = curDate
  Worksheets("Loads").Cells(n, 2) = plotp(4) / 2.54
    
  Worksheets("Plt_File").Cells(n, 1) = plotp(4)
  Worksheets("Plt_File").Cells(FlowMonth(iz), iz + 1) = plotp(4)
Loop
111 Close #1
If ny > 200 Then ny = 200
If ny > 0 Then
   ReDim outMax(1 To ny, 1 To 13)
   For r = 1 To ny
      For c = 0 To 12
         outMax(r, c + 1) = aMax(r - 1, c)
      Next c
   Next r
   Worksheets("Daily_Flows").Range("Q5").Resize(ny, 13).Value = outMax
End If
' DRAINMOD soil temperature (.ost of the same name): water temperature method 5
On Error GoTo -1
On Error Resume Next
ReadOstFile PltFile, n - 1, firstYear
If Err.Number <> 0 Then MsgBox "The soil temperature (.ost) file could not be read: " & Err.Description, vbExclamation, "DRAINMOD soil temperature"
On Error GoTo 0
Application.Calculation = xlCalculationAutomatic
Worksheets("Settings").Range("OptimizingArea") = ""
End Sub

Private Sub CommandButton2_Click()
Dim PltFile As String, NewPath As String

NewPath = GetFolder(CStr(Worksheets("New Flow File").Range("CurrentPath").Value))
If NewPath <> "" Then Worksheets("New Flow File").Range("CurrentPath") = NewPath
Worksheets("New Flow File").Visible = True
Worksheets("New Flow File").Activate
' site for the Daymet weather: the county centroid, unless one is entered
If IsEmpty(Worksheets("New Flow File").Range("SiteLat").Value) Or _
   IsEmpty(Worksheets("New Flow File").Range("SiteLon").Value) Then SetCountyCentroid True
' soil: SSURGO at the site (the old soil dropdown is not used)
On Error Resume Next
Worksheets("New Flow File").OLEObjects("ComboBox2").Visible = False
SetSoilChoiceList False      ' Soil box list for the selected state
On Error GoTo 0
RefreshSoilPreview
End Sub

Private Sub CommandButton3_Click()
Worksheets("Report").Visible = True
Worksheets("Report").Activate
End Sub

Private Sub CommandButton4_Click()
Application.Calculation = xlCalculationManual
Image1.Visible = True
OptionButton4.Visible = True
OptionButton5.Visible = True
OptionButton6.Visible = True
OptionButton7.Visible = True
OptionButton8.Visible = True
OptionButton9.Visible = True
OptionButton10.Visible = True
OptionButton11.Visible = True
OptionButton12.Visible = True
CommandButton5.Visible = True
End Sub

Private Sub CommandButton5_Click()
Image1.Visible = False
OptionButton4.Visible = False
OptionButton5.Visible = False
OptionButton6.Visible = False
OptionButton7.Visible = False
OptionButton8.Visible = False
OptionButton9.Visible = False
OptionButton10.Visible = False
OptionButton11.Visible = False
OptionButton12.Visible = False
CommandButton5.Visible = False
Application.Calculation = xlCalculationAutomatic
End Sub

Private Sub OptionButton1_Click()
If OptionButton1.Value = True Then
  Worksheets("Main").ComboBox1.Visible = True
  Worksheets("Main").Range("DesignLabel") = "Percentage of Tile Capacity"
  Worksheets("Main").Range("DesignLabel2") = "Type of Tile"
  Worksheets("Main").Range("DesignAmount") = 15
  Worksheets("Main").Range("FlowrateFlag") = 15
  
  Worksheets("Main").ComboBox1.Clear

   Worksheets("Main").ComboBox1.AddItem ("Single Wall")
   Worksheets("Main").ComboBox1.AddItem ("Dual Wall")

Worksheets("Main").ComboBox1.ListIndex = 0
End If
End Sub

Private Sub OptionButton10_Click()

If OptionButton10.Value = True Then
  Sheets("Main").Range("Conductivity") = 0.0226
  Sheets("Main").Range("Porosity") = 0.53
  TextBox2.text = OptionButton10.Caption
End If
  

End Sub

Private Sub OptionButton11_Click()

If OptionButton11.Value = True Then
  Sheets("Main").Range("Conductivity") = 0.0194
  Sheets("Main").Range("Porosity") = 0.47
  TextBox2.text = OptionButton11.Caption
End If
  
End Sub

Private Sub OptionButton12_Click()

If OptionButton12.Value = True Then
  Sheets("Main").Range("Conductivity") = 0.0174
  Sheets("Main").Range("Porosity") = 0.47
  TextBox2.text = OptionButton12.Caption
End If
  

End Sub

Private Sub OptionButton2_Click()
Dim MonthSelect As Range
If OptionButton2.Value = True Then
  Worksheets("Main").Range("DesignLabel") = "Return Period (Years)"
  Worksheets("Main").Range("DesignLabel2") = "Period of Interest"
  Worksheets("Main").Range("DesignAmount") = 10
    Worksheets("Main").Range("MRKFlag") = 0
    
Worksheets("Main").ComboBox1.Visible = True
  Set MonthSelect = Worksheets("Design Flows").Range("DesignMonth")
Worksheets("Main").ComboBox1.Clear
For i = 1 To MonthSelect.Count
   Worksheets("Main").ComboBox1.AddItem (MonthSelect(i))
Next i
Worksheets("Main").ComboBox1.ListIndex = 0
End If
End Sub
Private Sub OptionButton3_Click()
Dim MonthSelect As Range
If OptionButton3.Value = True Then
  Worksheets("Main").Range("DesignLabel") = "Return Period (Years)"
  Worksheets("Main").Range("DesignLabel2") = "Period of Interest"
  Worksheets("Main").Range("DesignAmount") = 10
  Worksheets("Main").Range("MRKFlag") = 1
Worksheets("Main").ComboBox1.Visible = True
  Set MonthSelect = Worksheets("Design Flows").Range("DesignMonth")
Worksheets("Main").ComboBox1.Clear
For i = 1 To MonthSelect.Count
   Worksheets("Main").ComboBox1.AddItem (MonthSelect(i))
Next i
Worksheets("Main").ComboBox1.ListIndex = 0
End If
End Sub


Private Sub OptionButton4_Click()

If OptionButton4.Value = True Then
  Sheets("Main").Range("Conductivity") = 0.0318
  Sheets("Main").Range("Porosity") = 0.59
  TextBox2.text = OptionButton4.Caption
End If
  
End Sub

Private Sub OptionButton5_Click()

If OptionButton5.Value = True Then
  Sheets("Main").Range("Conductivity") = 0.0276
  Sheets("Main").Range("Porosity") = 0.55
  TextBox2.text = OptionButton5.Caption
End If

End Sub

Private Sub OptionButton6_Click()

If OptionButton6.Value = True Then
  Sheets("Main").Range("Conductivity") = 0.0308
  Sheets("Main").Range("Porosity") = 0.54
  TextBox2.text = OptionButton6.Caption
End If
  
End Sub



Private Sub OptionButton7_Click()

If OptionButton7.Value = True Then
  Sheets("Main").Range("Conductivity") = 0.0266
  Sheets("Main").Range("Porosity") = 0.64
  TextBox2.text = OptionButton7.Caption
End If
  

End Sub



Private Sub OptionButton8_Click()

If OptionButton8.Value = True Then
  Sheets("Main").Range("Conductivity") = 0.02
  Sheets("Main").Range("Porosity") = 0.6
  TextBox2.text = OptionButton8.Caption
End If
  
End Sub


Private Sub OptionButton9_Click()

If OptionButton9.Value = True Then
  Sheets("Main").Range("Conductivity") = 0.0197
  Sheets("Main").Range("Porosity") = 0.59
  TextBox2.text = OptionButton9.Caption
End If
 
End Sub



Private Sub TextBox1_Change()

If OptionButton5.Value = True Then
  Sheets("Main").Range("Conductivity") = 0.0276
  Sheets("Main").Range("Porosity") = 0.55
End If
  
End Sub

' Woodchip list (cell under "Woodchip Properties"): conductivity and porosity
' come from the Woodchip Properties table on the Settings sheet; warn when the
' chosen row has no values yet.
Private Sub Worksheet_Change(ByVal Target As Range)
Dim choice As String, k As Variant, p As Variant, i As Variant
If Intersect(Target, Me.Range("WoodchipChoice")) Is Nothing Then Exit Sub
choice = Trim$(CStr(Me.Range("WoodchipChoice").Value))
If choice = "" Then Exit Sub
i = Application.Match(choice, ThisWorkbook.Names("WoodchipNames").RefersToRange, 0)
If IsError(i) Then Exit Sub
k = ThisWorkbook.Names("WoodchipK").RefersToRange.Cells(i, 1).Value
p = ThisWorkbook.Names("WoodchipPor").RefersToRange.Cells(i, 1).Value
If Not (IsNumeric(k) And Not IsEmpty(k) And IsNumeric(p) And Not IsEmpty(p)) Then
  MsgBox "Enter the conductivity (cm/s) and drainable porosity (%) for """ & choice & """ in the Woodchip " & _
         "Properties table on the Settings sheet (Johnson et al., 2022, supplementary Tables S2-S4).", _
         vbExclamation, "Woodchip properties"
End If
On Error Resume Next
TextBox2.text = choice
End Sub
