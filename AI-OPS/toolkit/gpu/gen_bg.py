# gen_bg.py --out <dir> [--n 2] [--steps 30] [--prompts prompts.json]
# SDXL background plates for thumbnails/graphics (no products, no text). Writes PNGs + timings.json.
import os,sys,json,time,argparse,torch
from diffusers import StableDiffusionXLPipeline
ap=argparse.ArgumentParser(); ap.add_argument('--out',required=True); ap.add_argument('--n',type=int,default=2)
ap.add_argument('--steps',type=int,default=30); ap.add_argument('--prompts',default=None); ap.add_argument('--fullvram',action='store_true'); a=ap.parse_args(); os.makedirs(a.out,exist_ok=True)
P=json.load(open(a.prompts)) if a.prompts else {
 "studio_night":"dark moody tech studio at night, graphite gray desk surface in foreground, soft blue and purple rim lights, shallow depth of field, bokeh, empty space in center, product photography backdrop, photorealistic, no text, no logo, no objects",
 "desk_setup":"clean modern desk setup background, dark matte desk, blurred monitor glow and keyboard in background, cool blue accent lighting, empty foreground for product, photorealistic, cinematic, no text, no people",
 "garage_workbench":"dark garage workbench with tools softly blurred in background, warm overhead light, concrete wall, empty wooden workbench surface in foreground, photorealistic, no text, no people",
 "outdoor_patio":"sunny backyard patio table, soft green lawn blurred in background, morning light, empty table surface in foreground, photorealistic, shallow depth of field, no text, no people"}
neg="text, watermark, logo, letters, signature, people, hands, blurry foreground, lowres, deformed"
t=time.time()
pipe=StableDiffusionXLPipeline.from_pretrained("stabilityai/stable-diffusion-xl-base-1.0",torch_dtype=torch.float16,variant="fp16",use_safetensors=True)
if a.fullvram: pipe.to("cuda")
else: pipe.enable_model_cpu_offload()  # Resolve/OBS/Chrome share the 12 GB; offload keeps SDXL from spilling into slow shared memory
pipe.vae.enable_tiling()
R={"load_s":round(time.time()-t,1),"imgs":{}}
for k,p in P.items():
    for i in range(a.n):
        if os.path.exists(os.path.join(a.out,"%s_%d.png"%(k,i))): continue
        g=torch.Generator("cuda").manual_seed(1000+i); t=time.time()
        im=pipe(p,negative_prompt=neg,width=1344,height=768,num_inference_steps=a.steps,guidance_scale=6.0,generator=g).images[0]
        torch.cuda.synchronize(); R["imgs"]["%s_%d"%(k,i)]=round(time.time()-t,1)
        im.save(os.path.join(a.out,"%s_%d.png"%(k,i))); print("done",k,i,R["imgs"]["%s_%d"%(k,i)],flush=True)
json.dump(R,open(os.path.join(a.out,"timings.json"),"w"),indent=1)
