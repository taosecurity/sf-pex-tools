; SPDX-License-Identifier: MIT
; Test script for sf-pex-tools. Written for the tests; it does nothing useful in a game.
ScriptName SfPexToolsTest:PexDoor extends SfPexToolsTest:PexDoorBase

Quest Property DoorQuest Auto
Int[] Codes

Event OnLoad()
    RegisterForRemoteEvent(Game.GetPlayer(), "OnLocationChange")
    StartTimer(Delay)
EndEvent

Event Actor.OnLocationChange(Actor akSender, Location akOldLoc, Location akNewLoc)
    Marker.MoveTo(akSender)
    Note("moved")
EndEvent

Event OnTimer(Int aiTimerID)
    SetOpen(aiTimerID > 1 && Codes.Length > 2)
    DoorQuest.SetStage(OpenStage + Codes[aiTimerID] * 2)
    DoorQuest.SetStage(100)
EndEvent

Function CleanUp()
    Parent.CleanUp()
    Debug.ExecuteConsole("prid " + Self.GetFormID())
EndFunction

State Locked
    Event OnActivate(ObjectReference akActionRef)
        Note("locked")
    EndEvent
EndState
