; SPDX-License-Identifier: MIT
; Test script for sf-pex-tools. Written for the tests; it does nothing useful in a game.
; src/summary's PexDoor with changes: OnLoad gained only trace lines, the others changed for real.
ScriptName SfPexToolsTest:PexDoor extends SfPexToolsTest:PexDoorBase

Struct Visit
    Int Count = 1
EndStruct

Quest Property DoorQuest Auto
GlobalVariable Property KeepOpen Auto
Int[] Codes
Guard DoorGuard ProtectsFunctionLogic

Event OnLoad()
    Debug.Trace("[SfPexToolsTest] loading, delay " + Delay + ", codes " + Codes.Length)
    RegisterForRemoteEvent(Game.GetPlayer(), "OnLocationChange")
    If Delay > 1 && DoorQuest
        Debug.Trace("[SfPexToolsTest] a long delay", 1)
    EndIf
    StartTimer(Delay)
EndEvent

Event Actor.OnLocationChange(Actor akSender, Location akOldLoc, Location akNewLoc)
    Note("moved")
    Marker.MoveTo(akSender)
EndEvent

Event OnTimer(Int aiTimerID)
    SetOpen(aiTimerID > 1 && Codes.Length > 2)
    If KeepOpen.GetValue() == 0
        DoorQuest.SetStage(OpenStage + Codes[aiTimerID] * 2)
    EndIf
    DoorQuest.SetStage(200)
EndEvent

Function CleanUp()
    Debug.Trace("[SfPexToolsTest] cleaning up " + Self.IsDisabled())
    Parent.CleanUp()
    Debug.ExecuteConsole("prid " + Self.GetFormID())
EndFunction

Bool Function Knock(Int aiTimes)
    Note("knock")
    Return aiTimes > 2
EndFunction
