; SPDX-License-Identifier: MIT
; Test script for sf-pex-tools. Written for the tests; it does nothing useful in a game.
; src/details' Lamp with small changes: Flash, Blink, Look and Count stayed the same, and Announce, Dim and Report changed only
; their trace text (built up in a variable or a parameter).
ScriptName SfPexToolsTest:Lamp extends ObjectReference Conditional

ObjectReference Property tempRef Auto
ObjectReference Property tempLast Auto
Bool Property bOpen Auto
Bool bLit

Struct Shade
    Int Level
EndStruct

Function Remember(ObjectReference akRef)
EndFunction

Function Forget(ObjectReference akRef)
    tempLast = akRef
    akRef.MoveTo(tempLast)
EndFunction

Function Check(Bool abOn)
    abOn = abOn && IsEnabled()
    bLit = bLit || abOn
EndFunction

Int Function Twice(Int aiCount) Global
    Return aiCount * 2
EndFunction

Function Again(Int aiCount)
    If aiCount > 1
        Int i = aiCount * 2
        SetScale(i)
    Else
        Int i = aiCount * 3
        SetScale(i)
    EndIf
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
    String report = "[SfPexToolsTest]"
    If bLit
        report = report + " lit " + tempRef
    EndIf
    Debug.Trace(report + " off")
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
    Int Level = akShade.Level
    Debug.Trace("[SfPexToolsTest] level " + Level)
    Return akShade.Level
EndFunction

Function Report(String asText)
    asText = "[SfPexToolsTest] " + asText
    Debug.Trace(asText)
EndFunction

Function Begin(Form akForm)
    (akForm as Scene).Start()
EndFunction

Function Repeat()
    Again(2)
EndFunction
