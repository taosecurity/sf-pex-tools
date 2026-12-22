; SPDX-License-Identifier: MIT
; Test script for sf-pex-tools. Written for the tests; it does nothing useful in a game.
; src/details' Lamp with small changes: Flash and Blink stayed the same, and Announce changed only its trace text.
ScriptName SfPexToolsTest:Lamp extends ObjectReference

ObjectReference Property tempRef Auto
ObjectReference Property tempLast Auto
Bool bLit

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

Function Announce()
    Debug.Trace("[SfPexToolsTest] off")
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

