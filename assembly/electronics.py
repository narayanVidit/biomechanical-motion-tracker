current=power
tray=link('Battery cradle')
cell=link('18650 cell')
box('Holder',(0,-25,7),(76,21,2.6),rubber,tray,.65)
for sign in [-1,1]:
 box('End stop',(37*sign,-25,16),(2,21,19),graphite,tray,.64)
 box('Guide rail',(0,-25+9.86*sign,12),(74,1.4,10),graphite,tray,.55)
 cyl('Plate',(35.95*sign,-25,17.4),5,.55,chrome,tray,.08,40,'x')
 cyl('Cap',(32.05*sign,-25,17.4),8.64,.8,silver,cell,.21,48,'x')
 ring('Crimp',(31.8*sign,-25,17.4),9.05,7.1,.94,rose,cell).rotation_euler.y=pi/2
cyl('Li-ion',(0,-25,17.4),9.05,64,rose,cell,.55,72,'x')
cyl('Button contact',(-32.97,-25,17.4),3,.98,chrome,cell,.21,36,'x')
cyl('Positive bus',(-34.68,-25,17.4),2.25,2.5,chrome,tray,.08,36,'x')
wire('Spring',[(32.5+3.1*i/120,-25+3.9*cos(i*pi/15),17.4+3.9*sin(i*pi/15)) for i in range(121)],.33,chrome,tray,'POLY')
plum=material('Cell ink','783566',.16,.5)
mark('Cell rating','+    INR18650     3.7 V    2200 mAh      -',(0,-25,26.49),2.22,plum,cell)
current=circuits
board=link('Perfboard')
esp=link('ESP32 DevKit')
boost=link('DC boost')
charge=link('Charging module')
imu=link('MPU6050')
box('FR4',(-2,10,12),(68,45,1.7),fr4,board,.65)
for x in [-31,27]:
 for y in [-7,27]:
  cyl('Standoff',(x,y,7.8),2,6.69,brass,base,.09,6)
  cyl('Stud',(x,y,13),1.52,.65,chrome,board)
# A single mesh for the copper annuli
def pads(xs,ys,z,p,m,diam=.81):
 vs=[];fs=[];dark=[];holes_f=[]
 for x in xs:
  for y in ys:
   start=len(vs);k=len(dark)
   for i in range(12):
    a=pi*i/6
    for radius in [diam,.37]:vs.append((x+radius*cos(a),y+radius*sin(a),z))
    dark.append((x+.38*cos(a),y+.38*sin(a),z-.01))
    j=start+2*i;b=start+2*((i+1)%12);fs.append((j,b,b+1,j+1))
   holes_f.append(tuple(range(k,k+12)))
 geom('Plated contacts',vs,fs,m,p);geom('Vias',dark,holes_f,rubber,p)
pads([-33.02+2.54*i for i in range(26)],[-10.16+i*2.54 for i in range(17)],12.88,board,copper)
box('DevKit V1',(-6,10.16,21.2),(52,27.6,1.45),pcb,esp,.29)
for i,y in enumerate([-1.27,21.59]):
 box('Socket',(-6,y,15.4),(38.3,2.5,5),graphite,board,.28)
 box('Pin header',(-6,y,19.25),(38.1,2.26,2.28),rubber,esp)
 pins='VIN GND D13 D12 D14 D27 D26 D25 D33 D32 D35 D34 VN VP EN' if i else '3V3 GND D15 D2 D4 RX2 TX2 D5 D18 D19 D21 RX TX D22 D23'
 for j,name in enumerate(pins.split()):
  x=11.78-j*2.54
  box('Pin',(x,y,17.73),(.62,.62,9.54),gold,esp,.03)
  cyl('Solder',(x,y,21.96),.81,.35,tin,esp,.09,12)
  mark('GPIO',name,(x,y+(1 if i else -1)*1.6,21.96),.98,ink,esp)
for x in [-29.94,18.1]:
 for y in [-1.4,21.72]:
  ring('Mount',(x,y,21.95),1.36,1,.18,tin,esp)
  cyl('Hole',(x,y,21.96),.97,.14,rubber,esp,.02,24)
box('RF module',(-18.62,10.16,22.45),(25.5,18.6,1),graphite,esp)
box('Shield',(-15.7,10.16,23.98),(18.7,16.44,2.2),silver,esp,.56)
engrave=material('Etched letters','444C56',.6,.39)
mark('Part','ESP32',(-15.7,11.5,25.11),3.16,engrave,esp)
mark('Series','WROOM-32',(-15.7,8.45,25.11),1.67,engrave,esp)
mark('RF','Wi-Fi   +   BT',(-15.7,5.5,25.11),1.06,engrave,esp)
for j in range(14):
 for y in [1,19.32]:box('Castellation',(-24.3+1.32*j,y,22.6),(.72,1.21,.81),gold,esp,.05)
wire('PCB antenna',[(-25.6 if (j//2)%2 else -30.5,3.5+1.6*((j+1)//2),23) for j in range(18)],.25,gold,esp,'POLY')
def ic(x,y,z,size,p):
 box('QFN',(x,y,z+.46),(size,size,.92),graphite,p,.12)
 for j in range(8):
  t=(j-3.5)*size/9
  for sign in [-1,1]:
   box('Leg',(x+t,y+sign*size*.53,z+.19),(.27,.86,.38),tin,p,.03)
   box('Leg',(x+sign*size*.53,y+t,z+.19),(.86,.27,.38),tin,p,.03)
 cyl('Index',(x-size*.32,y+size*.32,z+.93),.27,.04,silver,p,.01,12)
ic(6,10,21.98,6,esp)
def smd(x,y,z,p,m=graphite):
 box('SMD',(x,y,z+.36),(2,1.15,.72),tin,p,.09)
 box('Film',(x,y,z+.41),(1.32,1.2,.79),m,p,.06)
for x in [-3.7,-.5,2.7,6,9.3,12.6]:
 for y in [2.7,5.1,15.3,17.66]:smd(x,y,21.96,esp,random.choice([graphite,graphite,copper]))
for y in [7.65,10.16,12.65]:smd(-3.7,y,21.96,esp)
box('Regulator',(-.3,10,22.7),(3.4,5.9,1.48),rubber,esp)
for y,n in [(3,'EN'),(17.32,'BOOT')]:
 box('Tact switch',(17.26,y,22.9),(3.4,4.3,1.96),chrome,esp)
 cyl(n,(17.26,y,24.22),1.18,.91,graphite,esp)
 mark('ID',n,(13.96,y,21.96),.94,ink,esp)
def port(x,y,z,p):
 box('USB',(x,y,z),(6.1,8.42,3.6),chrome,p,.67)
 box('Receptacle',(x+3.06,y,z),(.1,7.23,2.44),rubber,p,.05)
 box('USB contacts',(x+3.13,y,z),(.1,5.81,.74),tin,p,.02)
port(17.6,10.16,23.77,esp)
def cap(x,y,z,p,rr=2.6):
 cyl('Capacitor',(x,y,z+4.2),rr,8.4,graphite,p,.3,32)
 cyl('Alloy',(x,y,z+8.4),rr*.87,.31,silver,p,.08,32)
 for a in [-1,1]:box('Vent',(x,y,z+8.57),(rr*1.28,.13,.06),engrave,p,.01).rotation_euler.z=a*.76
for y in [-8,-2]:cap(24.6,y,12.9,board,2.11)
box('Boost PCB',(-10,41,18),(36,14,1.53),blue,boost)
cap(-23,41,18.78,boost,3.27);cap(3,41,18.78,boost,3.23)
box('Inductor',(-6,41,21.5),(8.8,8.8,5.47),graphite,boost,.79)
mark('Coil','220',(-6,41,24.26),3,ink,boost)
box('Trimmer',(-15.93,41,23.1),(5.6,10.2,8.68),blue,boost,.31)
cyl('Trim',(-15.9,38.1,27.85),1.43,1,brass,boost)
box('Slot',(-15.9,38.1,28.37),(2.27,.42,.08),graphite,boost)
box('GY-521',(22,40.9,20),(21.8,16,1.56),blue,imu)
ic(22,42,20.8,4.6,imu)
pads([13.1+2.54*j for j in range(8)],[34.6],20.84,imu,gold)
for x in [14,30]:ring('Eyelet',(x,46.33,20.8),1.79,1.22,.22,gold,imu)
for y in [37.5,40,42.5]:
 for x in [16.2,27.8]:smd(x,y,20.82,imu)
mark('ID','MPU-6050',(22,46.4,20.86),1.37,ink,imu)
box('TP4056',(43,3,17),(18,17,1.52),blue,charge)
port(50.5,3,19.67,charge);ic(40,3,17.8,5,charge)
for y in [-3,9]:
 for x in [37,41,45,49]:smd(x,y,17.8,charge)
cyl('Piezo',(7,-44,16),5.88,9,rubber,base)
ring('Piezo top',(7,-44,20.6),5.7,1.5,.34,graphite,base)
switch=link('Rocker',None,base,(-32.9,-53.8,23.17));switch.rotation_euler.z=-.38
box('Switch shell',(0,0,0),(21,9,14),rubber,switch,.75)
box('Power',(0,-5,0),(16,5.6,10),graphite,switch,.8).rotation_euler.x=.27
current=cables
leads=[]
def lead(color,coords,w=.7):leads.append(wire('Lead',coords,w,color,None))
for j,m in enumerate([red,rubber]):
 lead(m,[(-35,-25+j*2,21),(-39,-19+j*2,27),(-40+j*2,17,27),(-35+j*2,36,32),(-26,39+j*3,19)],.91)
 lead(m,[(36,-23,20+j*2),(40+j*2,-17,23),(44+j*2,-10,25),(46+j*2,-3,18)],.91)
 lead(m,[(36,8-2*j,18),(33,15,26+j*2),(31,26,29+j*2),(16,28,24+j*2),(10,22,22+j)])
for j,m in enumerate([orange,azure,violet,rubber]):
 lead(m,[(14+j*2.54,34.6,21),(18+j*2,32,28),(24+j*2,18,31+j*.86),(23+j*2,-5,32+j*.8),(14+j,-9,29),(1+2.54*j,-8,13)])
lead(red,[(-31,-44,27),(-39,-39,32),(-42,-26,34),(-36,-24,23)])
lead(rubber,[(7,-44,18),(24,-43,26),(37,-34,29),(37,-23,19)])
