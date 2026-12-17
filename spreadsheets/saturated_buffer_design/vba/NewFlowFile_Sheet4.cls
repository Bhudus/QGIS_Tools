' Lists and cells that set others: state, county, site, soil and managed drainage
Private Sub Worksheet_Change(ByVal Target As Range)
    If Not Intersect(Target, Range("StateChoice")) Is Nothing Then
        If Range("StateChoice").Value <> "" Then StateChanged
    ElseIf Not Intersect(Target, Range("CountyChoice")) Is Nothing Then
        If Range("CountyChoice").Value <> "" Then CountyChanged
    ElseIf Not Intersect(Target, Range("ManagedChoice")) Is Nothing Then
        ShowManagedDrainage
    ElseIf Not Intersect(Target, Union(Range("SiteLat"), Range("SiteLon"), Range("MaxRoot"), Range("AvgRoot"), Range("SoilChoice"))) Is Nothing Then
        RefreshSoilPreview
    End If
End Sub
