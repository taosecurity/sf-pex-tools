; SPDX-License-Identifier: MIT
; Test script for sf-pex-tools. Written for the tests; it does nothing useful in a game.
; Lantern and Torch are one script under two names.
Scriptname SfPexToolsTest:Lantern extends ObjectReference

Struct Wick
    Int Inches = 3
    Bool Lit
EndStruct

CustomEvent Dimmed

Group Links
    SfPexToolsTest:Lantern Property NextOne Auto
    SfPexToolsTest:Lantern[] Property Others Auto
EndGroup

Wick Current

; the script's own type as a return type, a parameter, a local variable and a cast
SfPexToolsTest:Lantern Function Follow(SfPexToolsTest:Lantern akFrom, Int aiSteps)
    SfPexToolsTest:Lantern other = akFrom.GetLinkedRef() as SfPexToolsTest:Lantern
    If other && aiSteps > 0
        other.Shine(2.0)
        Return other.Follow(other.NextOne, aiSteps - 1)
    EndIf
    Return akFrom
EndFunction

Function Shine(Float afTime)
    Wick fresh = new Wick
    fresh.Inches = Half(8)
    Current = fresh
    Int i = 0
    While i < Others.Length
        Others[i].SetScale(afTime * SfPexToolsTest:Lantern.Half(i))
        i += 1
    EndWhile
EndFunction

Int Function Half(Int aiValue) global
    Return aiValue / 2
EndFunction

Function Watch(SfPexToolsTest:Lantern akOther)
    RegisterForCustomEvent(akOther, "Dimmed")
    SendCustomEvent("Dimmed")
    If (akOther as ObjectReference) is SfPexToolsTest:Lantern
        akOther.Shine(1.0)
    EndIf
    SfPexToolsTest:Lantern[] found = new SfPexToolsTest:Lantern[2]
    found[0] = akOther
    Others = found
EndFunction

Event SfPexToolsTest:Lantern.Dimmed(SfPexToolsTest:Lantern akSender, Var[] akArgs)
    akSender.Shine(3.0)
EndEvent
