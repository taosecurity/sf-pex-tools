; SPDX-License-Identifier: MIT
; Test script for sf-pex-tools. Written for the tests; it does nothing useful in a game.
; Lantern and Torch are one script under two names.
Scriptname SfPexToolsTest:Torch extends ObjectReference

Struct Wick
    Int Inches = 3
    Bool Lit
EndStruct

CustomEvent Dimmed

Group Links
    SfPexToolsTest:Torch Property NextOne Auto
    SfPexToolsTest:Torch[] Property Others Auto
EndGroup

Wick Current

; the script's own type as a return type, a parameter, a local variable and a cast
SfPexToolsTest:Torch Function Follow(SfPexToolsTest:Torch akFrom, Int aiSteps)
    SfPexToolsTest:Torch other = akFrom.GetLinkedRef() as SfPexToolsTest:Torch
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
        Others[i].SetScale(afTime * SfPexToolsTest:Torch.Half(i))
        i += 1
    EndWhile
EndFunction

Int Function Half(Int aiValue) global
    Return aiValue / 2
EndFunction

Function Watch(SfPexToolsTest:Torch akOther)
    RegisterForCustomEvent(akOther, "Dimmed")
    SendCustomEvent("Dimmed")
    If (akOther as ObjectReference) is SfPexToolsTest:Torch
        akOther.Shine(1.0)
    EndIf
    SfPexToolsTest:Torch[] found = new SfPexToolsTest:Torch[2]
    found[0] = akOther
    Others = found
EndFunction

Event SfPexToolsTest:Torch.Dimmed(SfPexToolsTest:Torch akSender, Var[] akArgs)
    akSender.Shine(3.0)
EndEvent
