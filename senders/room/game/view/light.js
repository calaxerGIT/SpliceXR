// Sunlight for every material: a sky painted once in high range, shadows that are sharp where they touch and soft farther off,
// light that comes through leaves and cloth, and beams in the haze where the ground leaves the sun a way through.
// One set of uniforms is shared, so nothing here costs a pass of its own.
import * as T from './three.module.min.js'

export const sun={beamMap:{value:null},beamMatrix:{value:new T.Matrix4()},beam:{value:0},sunWay:{value:new T.Vector3(0,1,0)},sunTint:{value:new T.Color(1,.8,.55)}}
export const lightwork=uniforms=>Object.assign(uniforms,sun)
/** steps: how often a beam is looked up along the view. */
export const BEAMS=`uniform sampler2D beamMap;uniform mat4 beamMatrix;uniform float beam;uniform vec3 sunWay,sunTint;
  float sunny(vec3 p){vec3 q=(beamMatrix*vec4(p,1.)).xyz;if(beam<=0.||any(lessThan(q,vec3(0.)))||any(greaterThan(q,vec3(1.))))return 1.;
    vec4 t=texture2D(beamMap,q.xy);return step(q.z-.004,dot(t,vec4(.99609375,.99609375/256.,.99609375/65536.,1./16777216.)));}
  vec3 haze(vec3 from,vec3 to,float steps,vec2 pixel){       // what the air between two points adds
    if(beam<=0.)return vec3(0.);
    vec3 way=to-from;float far=length(way);way/=far;far=min(far,52.);
    float start=fract(52.98*fract(dot(pixel,vec2(.0671,.00584)))),sum=0.;
    for(float i=0.;i<steps;i++)sum+=sunny(from+way*far*(i+start)/steps);
    float a=max(0.,dot(way,sunWay));
    return sunTint*beam*(sum/steps)*(.22+.5*a*a+2.*pow(a,10.))*(1.-exp(-far*.028));}`

/** Contact-hardening shadows in place of the built-in filter: look for what blocks the sun, then blur by how far away it is.
    metres: size of the shadow picture, depth: its reach. */
export function softShadows(metres,depth,pixels) {
  const spread=(depth*.055/metres*pixels).toFixed(2)          // pixels of blur for a blocker at the far end
  T.ShaderChunk.shadowmap_pars_fragment=T.ShaderChunk.shadowmap_pars_fragment.replace(/#if defined\( SHADOWMAP_TYPE_PCF \)[\s\S]*?#elif/,`#if defined( SHADOWMAP_TYPE_PCF )
    float turn=6.2832*fract(52.98*fract(dot(gl_FragCoord.xy,vec2(.0671,.00584)))),blocked=0.,above=0.;
    for(float i=0.;i<5.;i++){float a=turn+i*2.4;float z=unpackRGBAToDepth(texture2D(shadowMap,shadowCoord.xy+vec2(cos(a),sin(a))*sqrt((i+.5)/5.)*7./shadowMapSize));
      if(z<shadowCoord.z){blocked++;above+=z;}}
    if(blocked>0.){float wide=clamp((shadowCoord.z-above/blocked)*${spread},1.1,9.);shadow=0.;
      for(float i=0.;i<8.;i++){float a=turn+i*2.4;shadow+=.125*texture2DCompare(shadowMap,shadowCoord.xy+vec2(cos(a),sin(a))*sqrt((i+.5)/8.)*wide/shadowMapSize,shadowCoord.z);}}
  #elif`)
}

/** Paints the sky once into a cube of half floats. colours: {high, middle, low, under, lit, shade}. Returns {texture, dispose}. */
export function skyCube(renderer,colours,size=512) {
  const uniforms={sunWay:sun.sunWay}
  for (const k in colours) uniforms[k]={value:new T.Color(colours[k])}
  const shape=new T.BoxGeometry(2,2,2), material=new T.ShaderMaterial({side:T.BackSide,depthTest:false,uniforms,
    vertexShader:'varying vec3 d;void main(){d=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader:`varying vec3 d;uniform vec3 high,middle,low,under,lit,shade,sunWay;
      float r(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
      float v(vec2 p){vec2 i=floor(p),f=fract(p);f*=f*(3.-2.*f);return mix(mix(r(i),r(i+vec2(1.,0.)),f.x),mix(r(i+vec2(0.,1.)),r(i+vec2(1.)),f.x),f.y);}
      float puffs(vec2 p){float s=0.,a=.5;for(int i=0;i<6;i++){s+=a*v(p);p=mat2(1.6,1.2,-1.2,1.6)*p+3.1;a*=.5;}return s;}
      void main(){vec3 n=normalize(d);float s=max(0.,dot(n,sunWay));
        vec3 c=n.y>0.?mix(mix(low,middle,smoothstep(0.,.26,n.y)),high,smoothstep(.15,.8,n.y)):mix(low,under,smoothstep(0.,-.45,n.y));
        c+=vec3(1.,.74,.44)*(pow(s,10.)*.35+pow(s,48.)*1.2);
        if(n.y>.01){vec2 p=n.xz/(n.y+.16)*1.15;vec2 to=normalize(sunWay.xz)*.13;
          float h=puffs(p+puffs(p*.7)*.6),cover=smoothstep(.47,.74,h)*smoothstep(.01,.16,n.y),thick=clamp((puffs(p+to+puffs((p+to)*.7)*.6)-h)*3.2+.45,0.,1.);
          vec3 cloud=mix(lit,shade,thick)+vec3(1.,.72,.42)*pow(s,6.)*(1.-cover)*1.6;             // edges light up in front of the sun
          c=mix(c,cloud,cover*.9);}
        gl_FragColor=vec4(c,1.);}`})
  const target=new T.WebGLCubeRenderTarget(size,{type:T.HalfFloatType,generateMipmaps:false}), scene=new T.Scene()
  scene.add(new T.Mesh(shape,material))
  new T.CubeCamera(.1,10,target).update(renderer,scene)
  shape.dispose()
  material.dispose()
  return target
}
