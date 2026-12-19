from PIL import Image; import numpy as np
from v6_vision import classify_vec,exploded_board,X0,Y0
im=np.array(Image.open('pilot_v8_q03_run2/games/beginner_01_error.png').convert('RGB')); crop=im[Y0:Y0+160,X0:X0+160]; g=classify_vec(im,8,8); print(g.tolist())
for r in range(8):
 print(r,[exploded_board(crop[20*r:20*(r+1),20*c:20*(c+1)],0,0)[1] for c in range(8)])