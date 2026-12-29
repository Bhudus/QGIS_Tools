Attribute VB_Name = "Sheet5"
Attribute VB_Base = "0{00020820-0000-0000-C000-000000000046}"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = False
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = True
Attribute VB_TemplateDerived = False
Attribute VB_Customizable = True
Attribute VB_Control = "CommandButton2, 9, 0, MSForms, CommandButton"
Attribute VB_Control = "ComboBox3, 7, 1, MSForms, ComboBox"
Attribute VB_Control = "ComboBox2, 6, 2, MSForms, ComboBox"
Attribute VB_Control = "ComboBox1, 1, 3, MSForms, ComboBox"
Attribute VB_Control = "OptionButton1, 2, 4, MSForms, OptionButton"
Attribute VB_Control = "OptionButton2, 3, 5, MSForms, OptionButton"
Attribute VB_Control = "OptionButton3, 4, 6, MSForms, OptionButton"
Attribute VB_Control = "CommandButton1, 5, 7, MSForms, CommandButton"
Attribute VB_Control = "ComboBox4, 11, 8, MSForms, ComboBox"
Private Sub ComboBox1_Change()
Dim CropName As String, CropRange As Range, i As Integer
Dim CropNameFD As String, CropNameTS As String
Dim CropHeader As String, CropHD As Range
Dim FloodRange As Range, TextureRange As Range


If Loading Or ComboBox1.ListIndex < 0 Then Exit Sub

CropName = ComboBox1.Text
CropNameFD = CropName + "_FD"
CropNameTS = CropName + "_TS"
CropHeader = CropName + "_Head"

ComboBox1.Visible = False
ComboBox1.Visible = True


ThisWorkbook.Worksheets("LPI_Crops").Range("CropName") = CropName
Set CropRange = ThisWorkbook.Worksheets("Crops").Range(CropName)
Set CropHD = ThisWorkbook.Worksheets("Crops").Range(CropHeader)

For i = 2 To 57
ThisWorkbook.Worksheets("LPI_Crops").Cells(13, i + 1) = ""
ThisWorkbook.Worksheets("LPI_Crops").Cells(14, i + 1) = ""
ThisWorkbook.Worksheets("LPI_Crops").Cells(15, i + 1) = ""
Next i

j = 3: k = 0
For i = 2 To 57
If CropHD(1, i) <> "Null" And CropHD(1, i) <> "" Then
ThisWorkbook.Worksheets("LPI_Crops").Cells(13, j) = CropHD(2, i)
ThisWorkbook.Worksheets("LPI_Crops").Cells(14, j) = CropHD(1, i)
ThisWorkbook.Worksheets("LPI_Crops").Cells(15, j) = CropRange(13, i)
j = j + 1: k = k + 1
End If
Next i
ThisWorkbook.Worksheets("LPI_Crops").Cells(13, 2) = k


For i = 4 To 7
ThisWorkbook.Worksheets("LPI_Crops").Cells(20, i) = ""
ThisWorkbook.Worksheets("LPI_Crops").Cells(21, i) = ""
ThisWorkbook.Worksheets("LPI_Crops").Cells(22, i) = ""
Next i

j = 4: k = 1
For i = 61 To 64
If CropHD(1, i) <> "Null" And CropHD(1, i) <> "" Then
ThisWorkbook.Worksheets("LPI_Crops").Cells(20, j) = CropHD(2, i)
ThisWorkbook.Worksheets("LPI_Crops").Cells(21, j) = CropHD(1, i)
ThisWorkbook.Worksheets("LPI_Crops").Cells(22, j) = CropRange(13, i)
j = j + 1: k = k + 1
End If
Next i
ThisWorkbook.Worksheets("LPI_Crops").Cells(20, 2) = k


For i = 3 To 14
ThisWorkbook.Worksheets("LPI_Crops").Cells(27, i) = ""
ThisWorkbook.Worksheets("LPI_Crops").Cells(28, i) = ""
ThisWorkbook.Worksheets("LPI_Crops").Cells(29, i) = ""
Next i

j = 3: k = 0
For i = 65 To 74
If CropHD(1, i) <> "Null" And CropHD(1, i) <> "" Then
ThisWorkbook.Worksheets("LPI_Crops").Cells(27, j) = CropHD(2, i)
ThisWorkbook.Worksheets("LPI_Crops").Cells(28, j) = CropHD(1, i)
ThisWorkbook.Worksheets("LPI_Crops").Cells(29, j) = CropRange(13, i)
j = j + 1: k = k + 1
End If
Next i
ThisWorkbook.Worksheets("LPI_Crops").Cells(27, 2) = k


Set FloodRange = ThisWorkbook.Worksheets("Crops").Range(CropNameFD)
ThisWorkbook.Worksheets("LPI_Crops").Cells(36, 3) = FloodRange(2, 2)

ComboBox2.Clear
For i = 1 To FloodRange.Rows.Count
   ComboBox2.AddItem (FloodRange(i, 2))
Next i
ComboBox2.ListIndex = 1


Set TextureRange = ThisWorkbook.Worksheets("Crops").Range(CropNameTS)
ThisWorkbook.Worksheets("LPI_Crops").Cells(36, 6) = TextureRange(2, 2)

ComboBox3.Clear
For i = 1 To TextureRange.Rows.Count
   ComboBox3.AddItem (TextureRange(i, 2))
Next i
ComboBox3.ListIndex = 1

UpdateFactors
End Sub

Private Sub ComboBox2_Change()
Dim CropName As String, CropRange As Range
Dim CropNameFD As String

If Loading Or ComboBox2.ListIndex < 0 Then Exit Sub
ThisWorkbook.Worksheets("LPI_Crops").Cells(36, 3) = ComboBox2.Text
If ComboBox2.ListIndex = 0 Then
   ThisWorkbook.Worksheets("LPI_Crops").Range("FloodRating") = AskRating("Input the Flood/Drainage Rating", ThisWorkbook.Worksheets("LPI_Crops").Range("FloodRating").Value)
Else
     CropName = ThisWorkbook.Worksheets("LPI_Crops").Range("CropName"): CropNameFD = CropName + "_FD"
    Set CropRange = ThisWorkbook.Worksheets("Crops").Range(CropNameFD)
   ThisWorkbook.Worksheets("LPI_Crops").Range("FloodRating") = CropRange(ComboBox2.ListIndex + 1, 1)
End If
End Sub

Private Sub ComboBox3_Change()
Dim CropName As String, CropRange As Range
Dim CropNameTS As String

If Loading Or ComboBox3.ListIndex < 0 Then Exit Sub
ThisWorkbook.Worksheets("LPI_Crops").Cells(36, 6) = ComboBox3.Text
If ComboBox3.ListIndex = 0 Then
   ThisWorkbook.Worksheets("LPI_Crops").Range("TextureRating") = AskRating("Input the Texture/Structure Rating", ThisWorkbook.Worksheets("LPI_Crops").Range("TextureRating").Value)
Else
   CropName = ThisWorkbook.Worksheets("LPI_Crops").Range("CropName"): CropNameTS = CropName + "_TS"
   Set CropRange = ThisWorkbook.Worksheets("Crops").Range(CropNameTS)
   ThisWorkbook.Worksheets("LPI_Crops").Range("TextureRating") = CropRange(ComboBox3.ListIndex + 1, 1)
End If
End Sub

Private Sub ComboBox4_Change()
Dim SoilName As String, SoilRange As Range, i As Integer
Dim SoilNameFD As String, SoilNameTS As String
Dim SoilHeader As String, SoilHD As Range
Dim SFloodRange As Range, STextureRange As Range

If Loading Or ComboBox4.ListIndex < 0 Then Exit Sub
SoilName = ComboBox4.Text
ThisWorkbook.Worksheets("LPI_Crops").Range("SoilName") = SoilName

End Sub

Private Sub CommandButton1_Click()
InputLevel.Show
End Sub

Private Sub CommandButton2_Click()

UpdateFactors
 
End Sub

Private Sub UpdateFactors()
'The three factors are now formulas in C9, F9 and I9 and update by themselves
ThisWorkbook.Worksheets("LPI_Crops").Calculate
End Sub

Private Sub OptionButton1_Click()
If OptionButton1.Value = True Then ThisWorkbook.Worksheets("LPI_Crops").Range("InputLevel") = 1

End Sub

Private Sub OptionButton2_Click()
If OptionButton2.Value = True Then ThisWorkbook.Worksheets("LPI_Crops").Range("InputLevel") = 2

End Sub

Private Sub OptionButton3_Click()
If OptionButton3.Value = True Then ThisWorkbook.Worksheets("LPI_Crops").Range("InputLevel") = 3

End Sub

