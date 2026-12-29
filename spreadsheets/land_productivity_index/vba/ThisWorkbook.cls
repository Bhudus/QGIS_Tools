Attribute VB_Name = "ThisWorkbook"
Attribute VB_Base = "0{00020819-0000-0000-C000-000000000046}"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = False
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = True
Attribute VB_TemplateDerived = False
Attribute VB_Customizable = True
Private Sub Workbook_Open()
Dim LC As Object, L7 As Object, T7 As Worksheet, Crop As String

Set LC = ThisWorkbook.Worksheets("LPI_Crops")
Set L7 = ThisWorkbook.Worksheets("LPI")
Set T7 = ThisWorkbook.Worksheets("Table7")

On Error GoTo Finish
Loading = True

FillCombo LC.ComboBox4, ThisWorkbook.Worksheets("Soils").Range("SLsoils"), 1, 0
FillCombo LC.ComboBox1, ThisWorkbook.Worksheets("Crops").Range("SLcrops"), 1, 0
Crop = LC.Range("CropName").Value
FillCombo LC.ComboBox2, ThisWorkbook.Worksheets("Crops").Range(Crop & "_FD"), 2, 1
FillCombo LC.ComboBox3, ThisWorkbook.Worksheets("Crops").Range(Crop & "_TS"), 2, 1

T7.Range("Table7_Texture").WrapText = True
FillCombo L7.ComboBox1, T7.Range("Table7_Texture"), 2, 1
FillCombo L7.ComboBox2, T7.Range("Table7_Drainage"), 2, 1
FillCombo L7.ComboBox3, T7.Range("Table7_Inundation"), 2, 1
FillCombo L7.ComboBox4, T7.Range("Table7_SMR"), 2, 1

Finish:
Loading = False
If Err.Number <> 0 Then MsgBox "The lists could not be filled: " & Err.Description
End Sub
