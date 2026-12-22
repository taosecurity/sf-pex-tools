; SPDX-License-Identifier: MIT
; Test script for sf-pex-tools. Written for the tests; it does nothing useful in a game.
ScriptName SfPexToolsTest:Shelf extends ScriptObject

Struct Slot
    Int Row
EndStruct

Int Function Count(Var[] akThings)
    If akThings is Slot[]
        Return (akThings as Slot[]).Length
    ElseIf akThings is Form[]
        Return akThings.Length
    EndIf
    Return 0
EndFunction
