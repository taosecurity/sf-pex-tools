; SPDX-License-Identifier: MIT
; Test script for sf-pex-tools. Written for the tests; it does nothing useful in a game.
ScriptName SfPexToolsTest:Lamp extends ObjectReference Conditional

ObjectReference Property tempRef Auto
ObjectReference Property tempLast Auto
Bool Property bOpen Auto Conditional
Bool bLit

Struct Shade
    Int Level
EndStruct

Function Remember(ObjectReference akRef)
    tempRef = akRef
EndFunction

Function Forget(ObjectReference akRef)
    tempRef = akRef
    akRef.MoveTo(tempRef)
EndFunction

Function Check(Bool abOn)
    abOn = abOn && IsEnabled()
    bLit = bLit || abOn
EndFunction

Int Function Twice(Int aiCount)
    Return aiCount * 2
EndFunction

Function Count(Int aiCount)
    If aiCount > 1
        Int i = aiCount * 2
        SetScale(i)
    Else
        Int i = aiCount * 3
        SetScale(i)
    EndIf
EndFunction

Function Look()
    ObjectReference found = GetLinkedRef()
EndFunction

Function Announce()
    Debug.Trace("[SfPexToolsTest] on")
EndFunction

Function Blink(Float afSeconds, Bool abLoud)
    SetScale(afSeconds)
EndFunction

Function Flash(ObjectReference akRef)
    Blink(5, IsEnabled() && akRef.IsEnabled())
    Int left = 3
    While left > 0
        Blink(2, left > 1 || akRef.IsDisabled())
        left -= 1
    EndWhile
EndFunction

Int Function Dim(Shade akShade)
    Return akShade.Level
EndFunction

Function Report(String asText)
    Debug.Trace(asText)
EndFunction

Function Begin(Form akForm)
    (akForm as Quest).Start()
EndFunction

State Done
EndState
