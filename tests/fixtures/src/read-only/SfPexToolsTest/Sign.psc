ScriptName SfPexToolsTest:Sign
; Read-only properties: the compiler keeps the value of an AutoReadOnly one in the property's own Get function.

Int Property Lines = -3 AutoReadOnly
Float Property Share = 0.1 AutoReadOnly
Float Property Whole = 2 AutoReadOnly
Bool Property Lit = True AutoReadOnly
String Property Words = "Mind the \"gap\"" AutoReadOnly
String Property Blank = "" AutoReadOnly
Form Property Nothing = None AutoReadOnly
Int Property Height = 5 Auto Const
Int nailed = 4

Int Property Nails
  Int Function Get()
    return nailed
  EndFunction
EndProperty

Int Property Screws
  Int Function Get()
    return nailed + 1
  EndFunction
EndProperty

Int Property Hooks
  Int Function Get()
    return 8
  EndFunction
  Function Set(Int aiHooks)
    nailed = aiHooks
  EndFunction
EndProperty
