unless(axlOpenDesign(?design "src.brd" ?mode "wf") error("open"))
axlDBChangeDesignUnits("mils" 4)
unless(axlSetVariable("psmpath" "__PSM__") error("PSMPATH"))
unless(axlSetVariable("padpath" "__ROOT__/06_released/pad") error("PADPATH"))
unless(axlSetVariable("steppath" "__STEP__") error("STEPPATH"))
f=outfile("pins.txt")
step=outfile("step.txt")
foreach(n list(__NAMES__)
 s=axlLoadSymbol("PACKAGE" n)
 unless(s error("load"))
 fprintf(step "%s %L %L %L\n" n length(s->pins) s->prop->PKGDEF_STEP_FILE s->prop->PKGDEF_STEP_TRANSFORMATION)
 records=nil
 foreach(x s->pins
  line=sprintf(nil "%s %L %L %L %L %L %L %L" n x->number x->xy x->name x->rotation x->isThrough x->definition->drillDiameter x->definition->plating)
  foreach(z x->pads
   when(z->type=="REGULAR"
    line=strcat(line sprintf(nil " %L %L" z->layer z->bBox))))
  records=cons(line records)
 )
 foreach(x s->children
  unless(x->objType=="pin"
   line=sprintf(nil "%s %L %L %L %L %L" n x->objType x->layer x->bBox x->text x->rotation)
   when(member(x->objType list("path" "shape"))
    foreach(seg x->segments
     line=strcat(line sprintf(nil " %L %L %L %L %L %L" seg->objType seg->startEnd seg->bBox seg->width seg->center seg->isClockwise))))
   records=cons(line records)
  )
 )
 foreach(entry sort(records 'alphalessp) fprintf(f "%s\n" entry))
)
close(f)
close(step)
axlSaveDesign(?design "checked.brd" ?noConfirm t)
