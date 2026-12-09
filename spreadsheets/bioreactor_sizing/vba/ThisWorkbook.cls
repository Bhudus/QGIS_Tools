Attribute VB_Name = "ThisWorkbook"
Attribute VB_Base = "0{00020819-0000-0000-C000-000000000046}"
Attribute VB_GlobalNameSpace = False
Attribute VB_Creatable = False
Attribute VB_PredeclaredId = True
Attribute VB_Exposed = True
Attribute VB_TemplateDerived = False
Attribute VB_Customizable = True
Private Sub Workbook_open()
' the woodchip list on Main replaces the woodchip option buttons
On Error Resume Next
With Worksheets("Main")
  .OLEObjects("CommandButton4").Visible = False
  .OLEObjects("CommandButton5").Visible = False
  .OLEObjects("Image1").Visible = False
  .OLEObjects("OptionButton4").Visible = False
  .OLEObjects("OptionButton5").Visible = False
  .OLEObjects("OptionButton6").Visible = False
  .OLEObjects("OptionButton7").Visible = False
  .OLEObjects("OptionButton8").Visible = False
  .OLEObjects("OptionButton9").Visible = False
  .OLEObjects("OptionButton10").Visible = False
  .OLEObjects("OptionButton11").Visible = False
  .OLEObjects("OptionButton12").Visible = False
  .OLEObjects("TextBox2").Object.Text = CStr(.Range("WoodchipChoice").Value)
End With
On Error GoTo 0
On Error Resume Next
EnsureReportButton
EnsureMapButton
On Error GoTo 0
ClearSettings

ResetDesignPeriod

' first opening of this version: constant flow rate off by default (the
' check box's click routine sets the design flow and the colours)
ApplyNewDefaults

' open on Main with the title banner (picture BioreactorBanner, row 1) in view,
' like the banner on the Plot sheet of Pipe_Sizing.xlsm
Worksheets("Main").Activate
ActiveWindow.ScrollRow = 1
ActiveWindow.ScrollColumn = 1

End Sub
