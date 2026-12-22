; SPDX-License-Identifier: MIT
; Test script for sf-pex-tools. Written for the tests; it does nothing useful in a game.
ScriptName SfPexToolsTest:PexDoorBase extends ObjectReference

ObjectReference Property Marker Auto
Int Property OpenStage = 20 Auto Const
Float Property Delay = 0.1 Auto

Function Note(String asText)
    Debug.Trace("[SfPexToolsTest] " + asText)
EndFunction

Function CleanUp()
    Marker.DisableNoWait()
    Marker.Delete()
EndFunction
