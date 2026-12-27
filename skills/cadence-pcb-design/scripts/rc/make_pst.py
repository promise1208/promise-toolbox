from pathlib import Path
d=Path('netlist')
d.mkdir(exist_ok=False)
parts=[('J1','CONN','conn_2p_p254_th_v3','INPUT'),('J2','CONN','conn_2p_p254_th_v3','OUTPUT'),('R1','RES','r0603','10K'),('R2','RES','r0603','10K'),('R3','RES','r0603','100'),('C1','CAP','c0603','100n')]
nets={'SENSE_IN':['J1.1','R1.1'],'DIV':['R1.2','R2.1','R3.1'],'ADC_OUT':['R3.2','C1.1','J2.1'],'GND':['J1.2','R2.2','C1.2','J2.2']}
devs={}
chips='FILE_TYPE=LIBRARY_PARTS;\n'
# The 16.6 importer uses SOURCE_TOOL to select the Capture-format parser.
prt="""FILE_TYPE = EXPANDEDPARTLIST;
DIRECTIVES
 PST_VERSION='PST_HDL_CENTRIC_VERSION_0';
 ROOT_DRAWING='SAMPLE';
 SOURCE_TOOL='CAPTURE_WRITER';
END_DIRECTIVES;
"""
# Interface format is Capture-compatible. This data is generated directly for the demo.
net='FILE_TYPE = EXPANDEDNETLIST;\n'
for i,(ref,typ,foot,value) in enumerate(parts):
    dev=(typ+'_'+value).upper()
    path=f'@SAMPLE.SCH(SCH_1):INS{i+1000}@LIB.{typ}.NORMAL(CHIPS)'
    devs[ref]=path
    chips+=f"""primitive '{dev}';
  pin
    '1':
      PIN_NUMBER='(1)';
      PINUSE='UNSPEC';
    '2':
      PIN_NUMBER='(2)';
      PINUSE='UNSPEC';
  end_pin;
  body
    PART_NAME='{typ}';
    JEDEC_TYPE='{foot}';
    VALUE='{value}';
  end_body;
end_primitive;
""" if f"primitive '{dev}';" not in chips else ''
    prt+=f"""PART_NAME
 {ref} '{dev}':;
SECTION_NUMBER 1
 '{path}':
 C_PATH='{path.lower()}',
 P_PATH='{path.lower()}',
 PRIM_FILE='.\\pstchip.dat',
 SECTION='';
"""
for name,nodes in nets.items():
    net+=f"NET_NAME\n'{name}'\n '@SAMPLE.SCH(SCH_1):{name}':\n C_SIGNAL='@sample.sch(sch_1):{name.lower()}';\n"
    for contact in nodes:
        ref,pin=contact.split('.')
        net+=f"NODE_NAME\t{ref} {pin}\n '{devs[ref]}':\n '{pin}':;\n"
for k,s in [('pstchip',chips),('pstxprt',prt),('pstxnet',net)]:
    (d/(k+'.dat')).write_text(s+"END.\n",encoding="ascii")
