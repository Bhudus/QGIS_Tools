Attribute VB_Name = "Module1"
'True while Workbook_Open is refilling the lists, so the change events do not
'overwrite the values saved in the sheets
Public Loading As Boolean

Function Suitability(x As Double) As String
Dim SUI As String
If x >= 75 Then SUI = "S1"
If x >= 50 And x < 75 Then SUI = "S2"
If x >= 25 And x < 50 Then SUI = "S3"
If x >= 15 And x < 25 Then SUI = "N1"
If x < 15 Then SUI = "N2"
Suitability = SUI
End Function

Function Rating(x As Double, CropName As String, YCol As Integer) As Variant
   'Rating of the value x for one crop. YCol is the column of the crop table.
   'Volatile: the crop is passed by name, so Excel cannot see when the table changes
   Application.Volatile
   Rating = Interpolate(x, ThisWorkbook.Worksheets("Crops").Range(CropName), YCol)
End Function

Function Table7Rating(x As Double, Property7 As Range, YCol As Integer) As Variant
   'Rating of the value x from one of the Table 7 ranges
   Table7Rating = Interpolate(x, Property7, YCol)
End Function

Private Function Interpolate(x As Double, Table As Range, YCol As Integer) As Variant
   'Column 1 of Table holds the ratings, column YCol the property values (ascending).
   'Below the first or above the last value, the nearest rating is returned.
   Dim i As Long, k As Long, n As Long, v As Variant
   Dim x0 As Double, x1 As Double, y0 As Double, y1 As Double

   n = Table.Rows.Count
   k = 0
   For i = 1 To n
      v = Table.Cells(i, YCol).Value
      If IsEmpty(v) Or Not IsNumeric(v) Then
         'text or a blank in the table: show an error, not a wrong number
         Interpolate = CVErr(xlErrNA)
         Exit Function
      End If
      If CDbl(v) <= x Then k = i
   Next i

   If k = 0 Then
      Interpolate = Table.Cells(1, 1).Value
   ElseIf k = n Then
      Interpolate = Table.Cells(n, 1).Value
   Else
      x0 = Table.Cells(k, YCol).Value
      y0 = Table.Cells(k, 1).Value
      x1 = Table.Cells(k + 1, YCol).Value
      y1 = Table.Cells(k + 1, 1).Value
      If x = x0 Or x1 = x0 Then
         Interpolate = y0
      Else
         Interpolate = (x - x0) / (x1 - x0) * (y1 - y0) + y0
      End If
   End If
End Function

Function AskRating(Prompt As String, Current As Variant) As Variant
   'Asks for a user defined rating. Cancel or an invalid entry keeps the current one.
   Dim s As String
   AskRating = Current
   s = Trim(InputBox(Prompt & " (0 to 100)", "User defined rating"))
   If s = "" Then Exit Function
   If Not IsNumeric(s) Then
      MsgBox "Please enter a number from 0 to 100."
   ElseIf CDbl(s) < 0 Or CDbl(s) > 100 Then
      MsgBox "Please enter a number from 0 to 100."
   Else
      AskRating = CDbl(s)
   End If
End Function

Sub FillCombo(cbo As Object, Source As Range, Col As Long, Fallback As Long)
   'Refills a list and selects the entry that was selected when the file was saved
   Dim Keep As String, i As Long, Hit As Long
   Keep = cbo.Text
   Hit = -1
   cbo.Clear
   For i = 1 To Source.Rows.Count
      cbo.AddItem CStr(Source.Cells(i, Col).Value)
      If Hit < 0 And CStr(Source.Cells(i, Col).Value) = Keep Then Hit = i - 1
   Next i
   If Hit >= 0 Then
      cbo.ListIndex = Hit
   Else
      'nothing usable was saved: select the default and let its change event run
      Loading = False
      cbo.ListIndex = Fallback
      Loading = True
   End If
End Sub
