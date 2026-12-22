; SPDX-License-Identifier: MIT
; Test script for sf-pex-tools. Written for the tests; it does nothing useful in a game.
; src/summary's PexDoorBase with nothing but trace lines changed.
ScriptName SfPexToolsTest:PexDoorBase extends ObjectReference

ObjectReference Property Marker Auto
Int Property OpenStage = 20 Auto Const
Float Property Delay = 0.1 Auto

Function Note(String asText)
    Debug.Trace("[SfPexToolsTest] note")
    Debug.Trace(asText)
EndFunction

Function CleanUp()
    Debug.Trace("[SfPexToolsTest] deleting " + Marker)
    Marker.DisableNoWait()
    Marker.Delete()
EndFunction
