Attribute VB_Name = "Sheet5"
Attribute VB_Base = "0{00020820-0000-0000-C000-000000000046}"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = False
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = True
Attribute VB_TemplateDerived = False
Attribute VB_Customizable = True
Attribute VB_Control = "SpinButton1, 12, 2, MSForms, SpinButton"
Attribute VB_Control = "CommandButton2, 6, 3, MSForms, CommandButton"
Attribute VB_Control = "TextBox1, 5, 4, MSForms, TextBox"
Attribute VB_Control = "CommandButton1, 4, 5, MSForms, CommandButton"
Attribute VB_Control = "TextBox2, 11, 6, MSForms, TextBox"
'Public NextBlink As Double
'The cell that you want to blink


' Area to achieve the load reduction in TextBox1: the smallest bioreactor
' (length x width) within the ranges on this sheet, or the width for the
' current length ("Width only"). See OptimizeBioreactorSize (Module2).
Private Sub CommandButton1_Click()
Dim rgoal As Double
On Error GoTo Failed
rgoal = Val(TextBox1.Value)
Worksheets("Settings").Range("OptimizingArea") = ""
TextBox2.text = "Evaluating Desired Area"
TextBox2.Visible = True
DoEvents
Worksheets("Settings").Range("Blinkcell") = "Working": StartBlinking
OptimizeBioreactorSize rgoal
Done:
Worksheets("Settings").Range("Blinkcell") = "": StopBlinking
TextBox1.BringToFront
TextBox2.Visible = False
Exit Sub
Failed:
MsgBox "The size could not be optimized: " & Err.Description, vbExclamation, "Bioreactor size"
Resume Done
End Sub


Private Sub OptionButton1_Click()
If OptionButton1.Value = True Then Worksheets("Design Flows").Range("PipeIndex") = 1
End Sub

Private Sub OptionButton2_Click()
If OptionButton2.Value = True Then Worksheets("Design Flows").Range("PipeIndex") = 4
End Sub

' Stoplog settings to maximize load reduction: see OptimizeStoplogs (Module2)
' and the Stoplog Optimization inputs on this sheet.
Private Sub CommandButton2_Click()
On Error GoTo Failed
Worksheets("Settings").Range("Blinkcell") = "Optimizing": StartBlinking
TextBox2.text = "Optimizing Stoplog Settings"
TextBox2.Visible = True
DoEvents
OptimizeStoplogs
Done:
Application.StatusBar = False
TextBox2.Visible = False
Worksheets("Settings").Range("BlinkCell") = "": StopBlinking
Exit Sub
Failed:
MsgBox "The stoplog settings could not be optimized: " & Err.Description, vbExclamation, "Stoplog settings"
Resume Done
End Sub




'Start blinking
Private Sub StartBlinking()
    'Application.Goto Range("A1"), 1
    'If the color is red, change the color and text to white
    'If Range("BlinkCell").Interior.ColorIndex = 3 Then
        Range("BlinkCell").Interior.ColorIndex = 0
        'Range("BlinkCell").Value = "White"
    'If the color is white, change the color and text to red
   ' Else
        Range("BlinkCell").Interior.ColorIndex = 3
        'Range("BlinkCell").Value = "Red"
    'End If
    'Wait one second before changing the color again
   ' NextBlink = Now + TimeSerial(0, 0, 1)
   ' Application.OnTime NextBlink, "StartBlinking", , True
End Sub

'Stop blkinking
Private Sub StopBlinking()
    'Set color to white
    Range("BlinkCell").Interior.Color = RGB(114, 242, 104)
    'Clear the value in the cell
    'Range(BlinkCell).ClearContents
    'On Error Resume Next
   ' Application.OnTime NextBlink, "StartBlinking", , False
   ' Err.Clear
End Sub

' Raises or lowers all monthly water temperatures by 1 C: the entered values,
' or with a soil temperature method the soil-above-air offset (same shift).
Private Sub SpinButton1_Change()
Dim RangeWT As Range, ev As Boolean
If SpinButton1.Value = 0 Then Exit Sub
ev = Application.EnableEvents
Application.EnableEvents = False
Application.Calculation = xlCalculationManual
If Sheets("Settings").Range("WaterTempMethod").Value = 1 Then
  Set RangeWT = Sheets("Settings").Range("EnteredWaterTemp")
  For i = 1 To RangeWT.Count
    RangeWT(i) = RangeWT(i) + SpinButton1.Value
  Next i
Else
  Sheets("Settings").Range("SoilTOffset") = Sheets("Settings").Range("SoilTOffset") + SpinButton1.Value
End If
SpinButton1.Value = 0
Application.Calculation = xlCalculationAutomatic
Application.EnableEvents = ev
End Sub

' A temperature typed in the removal rate table (Mean Water Temperature) is
' kept as an entered value and the method switches to "Entered monthly
' values"; the cell gets back its link to the Used column.
Private Sub Worksheet_Change(ByVal Target As Range)
Dim wt As Range, cell As Range, k As Long, typed As Boolean, choice As String
' "Reset the stoplog table to" and "Copy to the Main contributing area" lists
If Not Intersect(Target, Me.Range("StopReset")) Is Nothing Then
  choice = Trim$(CStr(Me.Range("StopReset").Value))
  If choice = "" Then Exit Sub
  Application.EnableEvents = False
  On Error GoTo ActionDone
  If LCase$(Left$(choice, 4)) = "main" Then ApplyStoplogFromMain Else ApplyStoplogDefaults
  GoTo ActionDone
End If
If Not Intersect(Target, Me.Range("AreaUse")) Is Nothing Then
  choice = Trim$(CStr(Me.Range("AreaUse").Value))
  If choice = "" Then Exit Sub
  Application.EnableEvents = False
  On Error GoTo ActionDone
  UseContributingArea choice
  GoTo ActionDone
End If
Set wt = Me.Range("WaterTemperature")
If Intersect(Target, wt) Is Nothing Then Exit Sub
Application.EnableEvents = False
On Error GoTo Done
For Each cell In Intersect(Target, wt).Cells
  If Not cell.HasFormula Then
    k = cell.Row - wt.Row + 1
    If IsNumeric(cell.Value) And Not IsEmpty(cell.Value) Then
      Me.Range("EnteredWaterTemp").Cells(k, 1).Value = cell.Value
      typed = True
    End If
    cell.Formula = "=" & Me.Range("UsedWaterTemp").Cells(k, 1).Address(False, False)
  End If
Next cell
If typed Then Me.Range("WaterTempMethodName").Value = "Entered monthly values"
Done:
Application.EnableEvents = True
Exit Sub
ActionDone:
If Err.Number <> 0 Then MsgBox Err.Description, vbExclamation, "Settings"
Me.Range("StopReset").Value = ""
Me.Range("AreaUse").Value = ""
Application.EnableEvents = True
End Sub
