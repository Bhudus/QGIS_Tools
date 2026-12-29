Attribute VB_Name = "Sheet1"
Attribute VB_Base = "0{00020820-0000-0000-C000-000000000046}"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = False
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = True
Attribute VB_TemplateDerived = False
Attribute VB_Customizable = True
Attribute VB_Control = "CommandButton1, 1, 0, MSForms, CommandButton"
Attribute VB_Control = "CommandButton2, 3, 1, MSForms, CommandButton"
Attribute VB_Control = "CommandButton3, 4, 2, MSForms, CommandButton"
Attribute VB_Control = "CommandButton4, 5, 3, MSForms, CommandButton"
Attribute VB_Control = "ComboBox1, 12, 4, MSForms, ComboBox"
Attribute VB_Control = "ComboBox2, 15, 5, MSForms, ComboBox"
Attribute VB_Control = "ComboBox3, 16, 6, MSForms, ComboBox"
Attribute VB_Control = "ComboBox4, 20, 7, MSForms, ComboBox"
Private Sub ComboBox1_Change()
Dim Table7Range As Range, s As String
If Loading Or ComboBox1.ListIndex < 0 Then Exit Sub
If ComboBox1.ListIndex = 0 Then
   Me.Cells(11, 3) = AskRating("Input the Texture Value", Me.Cells(11, 3).Value)
   s = InputBox("Input the Texture Class")
   If s <> "" Then Me.Cells(10, 3) = s
Else
   Set Table7Range = ThisWorkbook.Worksheets("Table7").Range("Table7_Texture")
   Me.Cells(11, 3) = Table7Range(ComboBox1.ListIndex + 1, 1)
   Me.Cells(10, 3) = Table7Range(ComboBox1.ListIndex + 1, 3)
End If
End Sub

Private Sub ComboBox2_Change()
Dim Table7Range As Range, s As String
If Loading Or ComboBox2.ListIndex < 0 Then Exit Sub
If ComboBox2.ListIndex = 0 Then
   Me.Cells(11, 5) = AskRating("Input the Drainage Value", Me.Cells(11, 5).Value)
   s = InputBox("Input the Drainage Class")
   If s <> "" Then Me.Cells(10, 5) = s
Else
   Set Table7Range = ThisWorkbook.Worksheets("Table7").Range("Table7_Drainage")
   Me.Cells(11, 5) = Table7Range(ComboBox2.ListIndex + 1, 1)
   Me.Cells(10, 5) = Table7Range(ComboBox2.ListIndex + 1, 3)
End If
End Sub

Private Sub ComboBox3_Change()
Dim Table7Range As Range, s As String
If Loading Or ComboBox3.ListIndex < 0 Then Exit Sub
If ComboBox3.ListIndex = 0 Then
   Me.Cells(19, 5) = AskRating("Input the Inundation Value", Me.Cells(19, 5).Value)
   s = InputBox("Input the Inundation Class")
   If s <> "" Then Me.Cells(18, 5) = s
Else
   Set Table7Range = ThisWorkbook.Worksheets("Table7").Range("Table7_Inundation")
   Me.Cells(19, 5) = Table7Range(ComboBox3.ListIndex + 1, 1)
   Me.Cells(18, 5) = Table7Range(ComboBox3.ListIndex + 1, 3)
End If
End Sub

Private Sub ComboBox4_Change()
Dim Table7Range As Range, s As String
If Loading Or ComboBox4.ListIndex < 0 Then Exit Sub
If ComboBox4.ListIndex = 0 Then
   Me.Cells(28, 5) = AskRating("Input the Soil Moisture Regime Value", Me.Cells(28, 5).Value)
   s = InputBox("Input the Soil Moisture Regime Class")
   If s <> "" Then Me.Cells(27, 5) = s
Else
   Set Table7Range = ThisWorkbook.Worksheets("Table7").Range("Table7_SMR")
   Me.Cells(28, 5) = Table7Range(ComboBox4.ListIndex + 1, 1)
   Me.Cells(27, 5) = Table7Range(ComboBox4.ListIndex + 1, 3)
End If
End Sub

Private Sub CommandButton1_Click()
Table_7.Show
End Sub

Private Sub CommandButton2_Click()
Table_7.Show
End Sub

Private Sub CommandButton3_Click()
Table_7.Show
End Sub

Private Sub CommandButton4_Click()
Table_7.Show
End Sub
