Private Sub Workbook_Open()
' open on Main with the title banner in view, as Bioreactor Sizing does
On Error Resume Next
Worksheets("Main").Activate
ActiveWindow.ScrollRow = 1
ActiveWindow.ScrollColumn = 1
End Sub
