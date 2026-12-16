Private Sub Workbook_Open()
' open on Main with the title banner in view, as Bioreactor Sizing does
On Error Resume Next
Worksheets("Main").Activate
ActiveWindow.ScrollRow = 1
ActiveWindow.ScrollColumn = 1
End Sub

' the results follow each change of an input
Private Sub Workbook_SheetChange(ByVal Sh As Object, ByVal Target As Range)
If Sh.Name = "Main" Or Sh.Name = "Settings" Or Sh.Name = "Flows" Then AutoUpdate
End Sub
