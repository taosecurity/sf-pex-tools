; SPDX-License-Identifier: MIT
; Test script for sf-pex-tools. Written for the tests; it does nothing useful in a game.
; Everything the compiler writes differently with -optimize, as far as `summary --against` evens it out.
ScriptName SfPexToolsTest:Window extends ObjectReference

Bool Shut
Float Width

Bool Function Check(ObjectReference akRef, Bool abForce)
    Actor akActor = akRef as Actor
    Float distance = GetDistance(akRef)
    Int found = -1
    Width = 5
    SetScale(2)
    Shut = 1
    Bool near = distance > 10 && akActor != None
    Bool either = abForce || near && IsDisabled()
    If IsEnabled() == 1
        akActor = None
    EndIf
    While found < 3
        found += 1
    EndWhile
    Return either
EndFunction
