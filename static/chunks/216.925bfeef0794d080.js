"use strict";(self.webpackChunk_N_E=self.webpackChunk_N_E||[]).push([[216],{92216:(e,t,i)=>{let n,r;i.r(t),i.d(t,{AgentNetworkR3F:()=>T});var s=i(95155),a=i(12115),o=i(86595),l=i(30258),d=i(85339);let c=a.forwardRef(({children:e,enabled:t=!0,speed:i=1,rotationIntensity:n=1,floatIntensity:r=1,floatingRange:s=[-.1,.1],autoInvalidate:l=!1,...c},f)=>{let u=a.useRef(null);a.useImperativeHandle(f,()=>u.current,[]);let p=a.useRef(1e4*Math.random());return(0,o.F)(e=>{var a,o;if(!t||0===i)return;l&&e.invalidate();let c=p.current+e.clock.elapsedTime;u.current.rotation.x=Math.cos(c/4*i)/8*n,u.current.rotation.y=Math.sin(c/4*i)/8*n,u.current.rotation.z=Math.sin(c/4*i)/20*n;let f=Math.sin(c/4*i)/10;f=d.cj9.mapLinear(f,-.1,.1,null!=(a=null==s?void 0:s[0])?a:-.1,null!=(o=null==s?void 0:s[1])?o:.1),u.current.position.y=f*r,u.current.updateMatrix()}),a.createElement("group",c,a.createElement("group",{ref:u,matrixAutoUpdate:!1},e))});var f=i(39897),u=i(88945);let p=new d.NRn,h=new d.Pq0;class m extends d.CmU{constructor(){super(),this.isLineSegmentsGeometry=!0,this.type="LineSegmentsGeometry",this.setIndex([0,2,1,2,3,1,2,4,3,4,5,3,4,6,5,6,7,5]),this.setAttribute("position",new d.qtW([-1,2,0,1,2,0,-1,1,0,1,1,0,-1,0,0,1,0,0,-1,-1,0,1,-1,0],3)),this.setAttribute("uv",new d.qtW([-1,2,1,2,-1,1,1,1,-1,-1,1,-1,-1,-2,1,-2],2))}applyMatrix4(e){let t=this.attributes.instanceStart,i=this.attributes.instanceEnd;return void 0!==t&&(t.applyMatrix4(e),i.applyMatrix4(e),t.needsUpdate=!0),null!==this.boundingBox&&this.computeBoundingBox(),null!==this.boundingSphere&&this.computeBoundingSphere(),this}setPositions(e){let t;e instanceof Float32Array?t=e:Array.isArray(e)&&(t=new Float32Array(e));let i=new d.LuO(t,6,1);return this.setAttribute("instanceStart",new d.eHs(i,3,0)),this.setAttribute("instanceEnd",new d.eHs(i,3,3)),this.computeBoundingBox(),this.computeBoundingSphere(),this}setColors(e,t=3){let i;e instanceof Float32Array?i=e:Array.isArray(e)&&(i=new Float32Array(e));let n=new d.LuO(i,2*t,1);return this.setAttribute("instanceColorStart",new d.eHs(n,t,0)),this.setAttribute("instanceColorEnd",new d.eHs(n,t,t)),this}fromWireframeGeometry(e){return this.setPositions(e.attributes.position.array),this}fromEdgesGeometry(e){return this.setPositions(e.attributes.position.array),this}fromMesh(e){return this.fromWireframeGeometry(new d.XJ7(e.geometry)),this}fromLineSegments(e){let t=e.geometry;return this.setPositions(t.attributes.position.array),this}computeBoundingBox(){null===this.boundingBox&&(this.boundingBox=new d.NRn);let e=this.attributes.instanceStart,t=this.attributes.instanceEnd;void 0!==e&&void 0!==t&&(this.boundingBox.setFromBufferAttribute(e),p.setFromBufferAttribute(t),this.boundingBox.union(p))}computeBoundingSphere(){null===this.boundingSphere&&(this.boundingSphere=new d.iyt),null===this.boundingBox&&this.computeBoundingBox();let e=this.attributes.instanceStart,t=this.attributes.instanceEnd;if(void 0!==e&&void 0!==t){let i=this.boundingSphere.center;this.boundingBox.getCenter(i);let n=0;for(let r=0,s=e.count;r<s;r++)h.fromBufferAttribute(e,r),n=Math.max(n,i.distanceToSquared(h)),h.fromBufferAttribute(t,r),n=Math.max(n,i.distanceToSquared(h));this.boundingSphere.radius=Math.sqrt(n),isNaN(this.boundingSphere.radius)&&console.error("THREE.LineSegmentsGeometry.computeBoundingSphere(): Computed radius is NaN. The instanced position data is likely to have NaN values.",this)}}toJSON(){}applyMatrix(e){return console.warn("THREE.LineSegmentsGeometry: applyMatrix() has been renamed to applyMatrix4()."),this.applyMatrix4(e)}}var v=i(87548);let y=parseInt(d.sPf.replace(/\D+/g,""));class g extends d.BKk{constructor(e){super({type:"LineMaterial",uniforms:d.LlO.clone(d.LlO.merge([v.UniformsLib.common,v.UniformsLib.fog,{worldUnits:{value:1},linewidth:{value:1},resolution:{value:new d.I9Y(1,1)},dashOffset:{value:0},dashScale:{value:1},dashSize:{value:1},gapSize:{value:1}}])),vertexShader:`
				#include <common>
				#include <fog_pars_vertex>
				#include <logdepthbuf_pars_vertex>
				#include <clipping_planes_pars_vertex>

				uniform float linewidth;
				uniform vec2 resolution;

				attribute vec3 instanceStart;
				attribute vec3 instanceEnd;

				#ifdef USE_COLOR
					#ifdef USE_LINE_COLOR_ALPHA
						varying vec4 vLineColor;
						attribute vec4 instanceColorStart;
						attribute vec4 instanceColorEnd;
					#else
						varying vec3 vLineColor;
						attribute vec3 instanceColorStart;
						attribute vec3 instanceColorEnd;
					#endif
				#endif

				#ifdef WORLD_UNITS

					varying vec4 worldPos;
					varying vec3 worldStart;
					varying vec3 worldEnd;

					#ifdef USE_DASH

						varying vec2 vUv;

					#endif

				#else

					varying vec2 vUv;

				#endif

				#ifdef USE_DASH

					uniform float dashScale;
					attribute float instanceDistanceStart;
					attribute float instanceDistanceEnd;
					varying float vLineDistance;

				#endif

				void trimSegment( const in vec4 start, inout vec4 end ) {

					// trim end segment so it terminates between the camera plane and the near plane

					// conservative estimate of the near plane
					float a = projectionMatrix[ 2 ][ 2 ]; // 3nd entry in 3th column
					float b = projectionMatrix[ 3 ][ 2 ]; // 3nd entry in 4th column
					float nearEstimate = - 0.5 * b / a;

					float alpha = ( nearEstimate - start.z ) / ( end.z - start.z );

					end.xyz = mix( start.xyz, end.xyz, alpha );

				}

				void main() {

					#ifdef USE_COLOR

						vLineColor = ( position.y < 0.5 ) ? instanceColorStart : instanceColorEnd;

					#endif

					#ifdef USE_DASH

						vLineDistance = ( position.y < 0.5 ) ? dashScale * instanceDistanceStart : dashScale * instanceDistanceEnd;
						vUv = uv;

					#endif

					float aspect = resolution.x / resolution.y;

					// camera space
					vec4 start = modelViewMatrix * vec4( instanceStart, 1.0 );
					vec4 end = modelViewMatrix * vec4( instanceEnd, 1.0 );

					#ifdef WORLD_UNITS

						worldStart = start.xyz;
						worldEnd = end.xyz;

					#else

						vUv = uv;

					#endif

					// special case for perspective projection, and segments that terminate either in, or behind, the camera plane
					// clearly the gpu firmware has a way of addressing this issue when projecting into ndc space
					// but we need to perform ndc-space calculations in the shader, so we must address this issue directly
					// perhaps there is a more elegant solution -- WestLangley

					bool perspective = ( projectionMatrix[ 2 ][ 3 ] == - 1.0 ); // 4th entry in the 3rd column

					if ( perspective ) {

						if ( start.z < 0.0 && end.z >= 0.0 ) {

							trimSegment( start, end );

						} else if ( end.z < 0.0 && start.z >= 0.0 ) {

							trimSegment( end, start );

						}

					}

					// clip space
					vec4 clipStart = projectionMatrix * start;
					vec4 clipEnd = projectionMatrix * end;

					// ndc space
					vec3 ndcStart = clipStart.xyz / clipStart.w;
					vec3 ndcEnd = clipEnd.xyz / clipEnd.w;

					// direction
					vec2 dir = ndcEnd.xy - ndcStart.xy;

					// account for clip-space aspect ratio
					dir.x *= aspect;
					dir = normalize( dir );

					#ifdef WORLD_UNITS

						// get the offset direction as perpendicular to the view vector
						vec3 worldDir = normalize( end.xyz - start.xyz );
						vec3 offset;
						if ( position.y < 0.5 ) {

							offset = normalize( cross( start.xyz, worldDir ) );

						} else {

							offset = normalize( cross( end.xyz, worldDir ) );

						}

						// sign flip
						if ( position.x < 0.0 ) offset *= - 1.0;

						float forwardOffset = dot( worldDir, vec3( 0.0, 0.0, 1.0 ) );

						// don't extend the line if we're rendering dashes because we
						// won't be rendering the endcaps
						#ifndef USE_DASH

							// extend the line bounds to encompass  endcaps
							start.xyz += - worldDir * linewidth * 0.5;
							end.xyz += worldDir * linewidth * 0.5;

							// shift the position of the quad so it hugs the forward edge of the line
							offset.xy -= dir * forwardOffset;
							offset.z += 0.5;

						#endif

						// endcaps
						if ( position.y > 1.0 || position.y < 0.0 ) {

							offset.xy += dir * 2.0 * forwardOffset;

						}

						// adjust for linewidth
						offset *= linewidth * 0.5;

						// set the world position
						worldPos = ( position.y < 0.5 ) ? start : end;
						worldPos.xyz += offset;

						// project the worldpos
						vec4 clip = projectionMatrix * worldPos;

						// shift the depth of the projected points so the line
						// segments overlap neatly
						vec3 clipPose = ( position.y < 0.5 ) ? ndcStart : ndcEnd;
						clip.z = clipPose.z * clip.w;

					#else

						vec2 offset = vec2( dir.y, - dir.x );
						// undo aspect ratio adjustment
						dir.x /= aspect;
						offset.x /= aspect;

						// sign flip
						if ( position.x < 0.0 ) offset *= - 1.0;

						// endcaps
						if ( position.y < 0.0 ) {

							offset += - dir;

						} else if ( position.y > 1.0 ) {

							offset += dir;

						}

						// adjust for linewidth
						offset *= linewidth;

						// adjust for clip-space to screen-space conversion // maybe resolution should be based on viewport ...
						offset /= resolution.y;

						// select end
						vec4 clip = ( position.y < 0.5 ) ? clipStart : clipEnd;

						// back to clip space
						offset *= clip.w;

						clip.xy += offset;

					#endif

					gl_Position = clip;

					vec4 mvPosition = ( position.y < 0.5 ) ? start : end; // this is an approximation

					#include <logdepthbuf_vertex>
					#include <clipping_planes_vertex>
					#include <fog_vertex>

				}
			`,fragmentShader:`
				uniform vec3 diffuse;
				uniform float opacity;
				uniform float linewidth;

				#ifdef USE_DASH

					uniform float dashOffset;
					uniform float dashSize;
					uniform float gapSize;

				#endif

				varying float vLineDistance;

				#ifdef WORLD_UNITS

					varying vec4 worldPos;
					varying vec3 worldStart;
					varying vec3 worldEnd;

					#ifdef USE_DASH

						varying vec2 vUv;

					#endif

				#else

					varying vec2 vUv;

				#endif

				#include <common>
				#include <fog_pars_fragment>
				#include <logdepthbuf_pars_fragment>
				#include <clipping_planes_pars_fragment>

				#ifdef USE_COLOR
					#ifdef USE_LINE_COLOR_ALPHA
						varying vec4 vLineColor;
					#else
						varying vec3 vLineColor;
					#endif
				#endif

				vec2 closestLineToLine(vec3 p1, vec3 p2, vec3 p3, vec3 p4) {

					float mua;
					float mub;

					vec3 p13 = p1 - p3;
					vec3 p43 = p4 - p3;

					vec3 p21 = p2 - p1;

					float d1343 = dot( p13, p43 );
					float d4321 = dot( p43, p21 );
					float d1321 = dot( p13, p21 );
					float d4343 = dot( p43, p43 );
					float d2121 = dot( p21, p21 );

					float denom = d2121 * d4343 - d4321 * d4321;

					float numer = d1343 * d4321 - d1321 * d4343;

					mua = numer / denom;
					mua = clamp( mua, 0.0, 1.0 );
					mub = ( d1343 + d4321 * ( mua ) ) / d4343;
					mub = clamp( mub, 0.0, 1.0 );

					return vec2( mua, mub );

				}

				void main() {

					#include <clipping_planes_fragment>

					#ifdef USE_DASH

						if ( vUv.y < - 1.0 || vUv.y > 1.0 ) discard; // discard endcaps

						if ( mod( vLineDistance + dashOffset, dashSize + gapSize ) > dashSize ) discard; // todo - FIX

					#endif

					float alpha = opacity;

					#ifdef WORLD_UNITS

						// Find the closest points on the view ray and the line segment
						vec3 rayEnd = normalize( worldPos.xyz ) * 1e5;
						vec3 lineDir = worldEnd - worldStart;
						vec2 params = closestLineToLine( worldStart, worldEnd, vec3( 0.0, 0.0, 0.0 ), rayEnd );

						vec3 p1 = worldStart + lineDir * params.x;
						vec3 p2 = rayEnd * params.y;
						vec3 delta = p1 - p2;
						float len = length( delta );
						float norm = len / linewidth;

						#ifndef USE_DASH

							#ifdef USE_ALPHA_TO_COVERAGE

								float dnorm = fwidth( norm );
								alpha = 1.0 - smoothstep( 0.5 - dnorm, 0.5 + dnorm, norm );

							#else

								if ( norm > 0.5 ) {

									discard;

								}

							#endif

						#endif

					#else

						#ifdef USE_ALPHA_TO_COVERAGE

							// artifacts appear on some hardware if a derivative is taken within a conditional
							float a = vUv.x;
							float b = ( vUv.y > 0.0 ) ? vUv.y - 1.0 : vUv.y + 1.0;
							float len2 = a * a + b * b;
							float dlen = fwidth( len2 );

							if ( abs( vUv.y ) > 1.0 ) {

								alpha = 1.0 - smoothstep( 1.0 - dlen, 1.0 + dlen, len2 );

							}

						#else

							if ( abs( vUv.y ) > 1.0 ) {

								float a = vUv.x;
								float b = ( vUv.y > 0.0 ) ? vUv.y - 1.0 : vUv.y + 1.0;
								float len2 = a * a + b * b;

								if ( len2 > 1.0 ) discard;

							}

						#endif

					#endif

					vec4 diffuseColor = vec4( diffuse, alpha );
					#ifdef USE_COLOR
						#ifdef USE_LINE_COLOR_ALPHA
							diffuseColor *= vLineColor;
						#else
							diffuseColor.rgb *= vLineColor;
						#endif
					#endif

					#include <logdepthbuf_fragment>

					gl_FragColor = diffuseColor;

					#include <tonemapping_fragment>
					#include <${y>=154?"colorspace_fragment":"encodings_fragment"}>
					#include <fog_fragment>
					#include <premultiplied_alpha_fragment>

				}
			`,clipping:!0}),this.isLineMaterial=!0,this.onBeforeCompile=function(){this.transparent?this.defines.USE_LINE_COLOR_ALPHA="1":delete this.defines.USE_LINE_COLOR_ALPHA},Object.defineProperties(this,{color:{enumerable:!0,get:function(){return this.uniforms.diffuse.value},set:function(e){this.uniforms.diffuse.value=e}},worldUnits:{enumerable:!0,get:function(){return"WORLD_UNITS"in this.defines},set:function(e){!0===e?this.defines.WORLD_UNITS="":delete this.defines.WORLD_UNITS}},linewidth:{enumerable:!0,get:function(){return this.uniforms.linewidth.value},set:function(e){this.uniforms.linewidth.value=e}},dashed:{enumerable:!0,get:function(){return"USE_DASH"in this.defines},set(e){!!e!="USE_DASH"in this.defines&&(this.needsUpdate=!0),!0===e?this.defines.USE_DASH="":delete this.defines.USE_DASH}},dashScale:{enumerable:!0,get:function(){return this.uniforms.dashScale.value},set:function(e){this.uniforms.dashScale.value=e}},dashSize:{enumerable:!0,get:function(){return this.uniforms.dashSize.value},set:function(e){this.uniforms.dashSize.value=e}},dashOffset:{enumerable:!0,get:function(){return this.uniforms.dashOffset.value},set:function(e){this.uniforms.dashOffset.value=e}},gapSize:{enumerable:!0,get:function(){return this.uniforms.gapSize.value},set:function(e){this.uniforms.gapSize.value=e}},opacity:{enumerable:!0,get:function(){return this.uniforms.opacity.value},set:function(e){this.uniforms.opacity.value=e}},resolution:{enumerable:!0,get:function(){return this.uniforms.resolution.value},set:function(e){this.uniforms.resolution.value.copy(e)}},alphaToCoverage:{enumerable:!0,get:function(){return"USE_ALPHA_TO_COVERAGE"in this.defines},set:function(e){!!e!="USE_ALPHA_TO_COVERAGE"in this.defines&&(this.needsUpdate=!0),!0===e?(this.defines.USE_ALPHA_TO_COVERAGE="",this.extensions.derivatives=!0):(delete this.defines.USE_ALPHA_TO_COVERAGE,this.extensions.derivatives=!1)}}}),this.setValues(e)}}let x=y>=125?"uv1":"uv2",b=new d.IUQ,w=new d.Pq0,S=new d.Pq0,E=new d.IUQ,_=new d.IUQ,A=new d.IUQ,L=new d.Pq0,U=new d.kn4,M=new d.cZY,z=new d.Pq0,j=new d.NRn,C=new d.iyt,B=new d.IUQ;function O(e,t,i){return B.set(0,0,-t,1).applyMatrix4(e.projectionMatrix),B.multiplyScalar(1/B.w),B.x=r/i.width,B.y=r/i.height,B.applyMatrix4(e.projectionMatrixInverse),B.multiplyScalar(1/B.w),Math.abs(Math.max(B.x,B.y))}class P extends d.eaF{constructor(e=new m,t=new g({color:0xffffff*Math.random()})){super(e,t),this.isLineSegments2=!0,this.type="LineSegments2"}computeLineDistances(){let e=this.geometry,t=e.attributes.instanceStart,i=e.attributes.instanceEnd,n=new Float32Array(2*t.count);for(let e=0,r=0,s=t.count;e<s;e++,r+=2)w.fromBufferAttribute(t,e),S.fromBufferAttribute(i,e),n[r]=0===r?0:n[r-1],n[r+1]=n[r]+w.distanceTo(S);let r=new d.LuO(n,2,1);return e.setAttribute("instanceDistanceStart",new d.eHs(r,1,0)),e.setAttribute("instanceDistanceEnd",new d.eHs(r,1,1)),this}raycast(e,t){let i,s,a=this.material.worldUnits,o=e.camera;null!==o||a||console.error('LineSegments2: "Raycaster.camera" needs to be set in order to raycast against LineSegments2 while worldUnits is set to false.');let l=void 0!==e.params.Line2&&e.params.Line2.threshold||0;n=e.ray;let c=this.matrixWorld,f=this.geometry,u=this.material;if(r=u.linewidth+l,null===f.boundingSphere&&f.computeBoundingSphere(),C.copy(f.boundingSphere).applyMatrix4(c),a)i=.5*r;else{let e=Math.max(o.near,C.distanceToPoint(n.origin));i=O(o,e,u.resolution)}if(C.radius+=i,!1!==n.intersectsSphere(C)){if(null===f.boundingBox&&f.computeBoundingBox(),j.copy(f.boundingBox).applyMatrix4(c),a)s=.5*r;else{let e=Math.max(o.near,j.distanceToPoint(n.origin));s=O(o,e,u.resolution)}j.expandByScalar(s),!1!==n.intersectsBox(j)&&(a?function(e,t){let i=e.matrixWorld,s=e.geometry,a=s.attributes.instanceStart,o=s.attributes.instanceEnd,l=Math.min(s.instanceCount,a.count);for(let s=0;s<l;s++){M.start.fromBufferAttribute(a,s),M.end.fromBufferAttribute(o,s),M.applyMatrix4(i);let l=new d.Pq0,c=new d.Pq0;n.distanceSqToSegment(M.start,M.end,c,l),c.distanceTo(l)<.5*r&&t.push({point:c,pointOnLine:l,distance:n.origin.distanceTo(c),object:e,face:null,faceIndex:s,uv:null,[x]:null})}}(this,t):function(e,t,i){let s=t.projectionMatrix,a=e.material.resolution,o=e.matrixWorld,l=e.geometry,c=l.attributes.instanceStart,f=l.attributes.instanceEnd,u=Math.min(l.instanceCount,c.count),p=-t.near;n.at(1,A),A.w=1,A.applyMatrix4(t.matrixWorldInverse),A.applyMatrix4(s),A.multiplyScalar(1/A.w),A.x*=a.x/2,A.y*=a.y/2,A.z=0,L.copy(A),U.multiplyMatrices(t.matrixWorldInverse,o);for(let t=0;t<u;t++){if(E.fromBufferAttribute(c,t),_.fromBufferAttribute(f,t),E.w=1,_.w=1,E.applyMatrix4(U),_.applyMatrix4(U),E.z>p&&_.z>p)continue;if(E.z>p){let e=E.z-_.z,t=(E.z-p)/e;E.lerp(_,t)}else if(_.z>p){let e=_.z-E.z,t=(_.z-p)/e;_.lerp(E,t)}E.applyMatrix4(s),_.applyMatrix4(s),E.multiplyScalar(1/E.w),_.multiplyScalar(1/_.w),E.x*=a.x/2,E.y*=a.y/2,_.x*=a.x/2,_.y*=a.y/2,M.start.copy(E),M.start.z=0,M.end.copy(_),M.end.z=0;let l=M.closestPointToPointParameter(L,!0);M.at(l,z);let u=d.cj9.lerp(E.z,_.z,l),h=u>=-1&&u<=1,m=L.distanceTo(z)<.5*r;if(h&&m){M.start.fromBufferAttribute(c,t),M.end.fromBufferAttribute(f,t),M.start.applyMatrix4(o),M.end.applyMatrix4(o);let r=new d.Pq0,s=new d.Pq0;n.distanceSqToSegment(M.start,M.end,s,r),i.push({point:s,pointOnLine:r,distance:n.origin.distanceTo(s),object:e,face:null,faceIndex:t,uv:null,[x]:null})}}}(this,o,t))}}onBeforeRender(e){let t=this.material.uniforms;t&&t.resolution&&(e.getViewport(b),this.material.uniforms.resolution.value.set(b.z,b.w))}}class D extends m{constructor(){super(),this.isLineGeometry=!0,this.type="LineGeometry"}setPositions(e){let t=e.length-3,i=new Float32Array(2*t);for(let n=0;n<t;n+=3)i[2*n]=e[n],i[2*n+1]=e[n+1],i[2*n+2]=e[n+2],i[2*n+3]=e[n+3],i[2*n+4]=e[n+4],i[2*n+5]=e[n+5];return super.setPositions(i),this}setColors(e,t=3){let i=e.length-t,n=new Float32Array(2*i);if(3===t)for(let r=0;r<i;r+=t)n[2*r]=e[r],n[2*r+1]=e[r+1],n[2*r+2]=e[r+2],n[2*r+3]=e[r+3],n[2*r+4]=e[r+4],n[2*r+5]=e[r+5];else for(let r=0;r<i;r+=t)n[2*r]=e[r],n[2*r+1]=e[r+1],n[2*r+2]=e[r+2],n[2*r+3]=e[r+3],n[2*r+4]=e[r+4],n[2*r+5]=e[r+5],n[2*r+6]=e[r+6],n[2*r+7]=e[r+7];return super.setColors(n,t),this}fromLine(e){let t=e.geometry;return this.setPositions(t.attributes.position.array),this}}class I extends P{constructor(e=new D,t=new g({color:0xffffff*Math.random()})){super(e,t),this.isLine2=!0,this.type="Line2"}}let R=a.forwardRef(function({points:e,color:t=0xffffff,vertexColors:i,linewidth:n,lineWidth:r,segments:s,dashed:l,...c},f){var p,h;let v=(0,o.D)(e=>e.size),y=a.useMemo(()=>s?new P:new I,[s]),[x]=a.useState(()=>new g),b=(null==i||null==(p=i[0])?void 0:p.length)===4?4:3,w=a.useMemo(()=>{let n=s?new m:new D,r=e.map(e=>{let t=Array.isArray(e);return e instanceof d.Pq0||e instanceof d.IUQ?[e.x,e.y,e.z]:e instanceof d.I9Y?[e.x,e.y,0]:t&&3===e.length?[e[0],e[1],e[2]]:t&&2===e.length?[e[0],e[1],0]:e});if(n.setPositions(r.flat()),i){t=0xffffff;let e=i.map(e=>e instanceof d.Q1f?e.toArray():e);n.setColors(e.flat(),b)}return n},[e,s,i,b]);return a.useLayoutEffect(()=>{y.computeLineDistances()},[e,y]),a.useLayoutEffect(()=>{l?x.defines.USE_DASH="":delete x.defines.USE_DASH,x.needsUpdate=!0},[l,x]),a.useEffect(()=>()=>{w.dispose(),x.dispose()},[w]),a.createElement("primitive",(0,u.A)({object:y,ref:f},c),a.createElement("primitive",{object:w,attach:"geometry"}),a.createElement("primitive",(0,u.A)({object:x,attach:"material",color:t,vertexColors:!!i,resolution:[v.width,v.height],linewidth:null!=(h=null!=n?n:r)?h:1,dashed:l,transparent:4===b},c)))});var F=i(16750);function H(e){let{nodes:t,labels:i,labelButtons:n,selectedId:r,onSelect:l}=e,u=(0,a.useRef)(null),p=(0,a.useRef)([]),h=(0,a.useRef)(new d.Pq0),m=t.filter(e=>"central_manager"!==e.id);return(0,o.F)(e=>{let{clock:t,camera:r,size:s}=e,a=t.getElapsedTime();for(let{id:e,pos:t}of(u.current&&(u.current.rotation.y=.35*a),m.forEach((e,t)=>{let i=p.current[t];if(!i)return;let n=(.4*a+.2*t)%1;i.position.set(d.cj9.lerp(e.pos[0],0,n),d.cj9.lerp(e.pos[1],.35,n),d.cj9.lerp(e.pos[2],0,n))}),i)){let i=n.get(e);if(!i)continue;let a=h.current.set(...t).project(r),o=1>=Math.abs(a.x)&&1>=Math.abs(a.y)&&1>=Math.abs(a.z);i.style.visibility=o?"visible":"hidden",o&&(i.style.left="".concat((a.x+1)*s.width/2,"px"),i.style.top="".concat((1-a.y)*s.height/2,"px"))}}),(0,s.jsxs)(s.Fragment,{children:[(0,s.jsx)("ambientLight",{intensity:1.1,color:"#F4F1E9"}),(0,s.jsx)("directionalLight",{position:[5,9,6],intensity:1.55,color:"#FFF7E8"}),(0,s.jsx)("pointLight",{position:[-4,4,4],intensity:1.2,color:"#527464"}),(0,s.jsx)("pointLight",{position:[4,4,-4],intensity:1.1,color:"#B58B64"}),(0,s.jsxs)("mesh",{position:[0,-1.35,0],rotation:[-Math.PI/2,0,0],children:[(0,s.jsx)("ringGeometry",{args:[3.15,3.2,64]}),(0,s.jsx)("meshBasicMaterial",{color:"#D9D7CC",transparent:!0,opacity:.28})]}),(0,s.jsxs)("mesh",{position:[0,.35,0],rotation:[Math.PI/2,0,0],children:[(0,s.jsx)("torusGeometry",{args:[3.2,.015,12,80]}),(0,s.jsx)("meshStandardMaterial",{color:"#527464",roughness:.45})]}),(0,s.jsx)("group",{position:[0,.35,0],onClick:e=>{e.stopPropagation(),l("central_manager")},children:(0,s.jsx)(c,{speed:1.2,rotationIntensity:.15,floatIntensity:.15,children:(0,s.jsxs)("mesh",{ref:u,scale:"central_manager"===r?1.15:1,children:[(0,s.jsx)("octahedronGeometry",{args:[.64,0]}),(0,s.jsx)("meshStandardMaterial",{color:"#B58B64",emissive:"#B58B64",emissiveIntensity:"central_manager"===r?.32:.14,metalness:.45,roughness:.28})]})})}),m.map((e,t)=>{let i=r===e.id;return(0,s.jsxs)("group",{children:[(0,s.jsx)("group",{position:e.pos,onClick:t=>{t.stopPropagation(),l(e.id)},children:(0,s.jsx)(f.b,{args:[.6,.6,.6],radius:.1,scale:i?1.16:1,children:(0,s.jsx)("meshStandardMaterial",{color:e.color,emissive:e.color,emissiveIntensity:i?.25:.08,metalness:.28,roughness:.4})})}),(0,s.jsx)(R,{points:[e.pos,[0,.35,0]],color:i?"#B58B64":"#527464",lineWidth:i?2:1.1,transparent:!0,opacity:i?.85:.4}),(0,s.jsxs)("mesh",{ref:e=>{p.current[t]=e},children:[(0,s.jsx)("sphereGeometry",{args:[.065,10,10]}),(0,s.jsx)("meshBasicMaterial",{color:"#F4F1E9"})]})]},e.id)}),(0,s.jsx)(F.N,{enablePan:!1,minDistance:5,maxDistance:13,maxPolarAngle:Math.PI/2})]})}function T(e){var t,i;let{nodes:n,selectedId:r,onSelect:o}=e,d=(0,a.useRef)(new Map),c=[{id:"central_manager",label:null!=(i=null==(t=n.find(e=>"central_manager"===e.id))?void 0:t.label)?i:"Central AI Manager",pos:[0,1.37,0]}];for(let{id:e,label:t,pos:[i,r,s]}of n)"central_manager"!==e&&c.push({id:e,label:t,pos:[i,r+.76,s]});return(0,s.jsxs)("div",{className:"relative h-[380px] w-full overflow-hidden rounded-lg border border-[#2C3B32] bg-[#19251F] sm:h-[420px]",children:[(0,s.jsxs)("div",{className:"pointer-events-none absolute left-4 top-4 z-10 flex flex-wrap items-center gap-2",children:[(0,s.jsx)("span",{className:"rounded border border-[#B58B64]/40 bg-[#19251F]/90 px-2.5 py-1 text-[11px] font-medium text-[#E4C5A6]",children:"Interactive Coordination Graph"}),(0,s.jsx)("span",{className:"rounded border border-[#2C3B32] bg-[#121A16]/85 px-2.5 py-1 text-[11px] text-[#A6B2A9]",children:"Drag to orbit \xb7 Click any node to inspect"})]}),(0,s.jsxs)(l.Hl,{camera:{position:[0,3.6,8.2],fov:42},dpr:[1,1.75],children:[(0,s.jsx)("color",{attach:"background",args:["#19251F"]}),(0,s.jsx)(H,{nodes:n,labels:c,labelButtons:d.current,selectedId:r,onSelect:o})]}),(0,s.jsx)("div",{className:"pointer-events-none absolute inset-0",children:c.map(e=>{let{id:t,label:i}=e;return(0,s.jsx)("button",{ref:e=>{e?d.current.set(t,e):d.current.delete(t)},type:"button","aria-pressed":r===t,onClick:()=>o(t),className:"pointer-events-auto invisible absolute -translate-x-1/2 -translate-y-1/2 whitespace-nowrap rounded-md border px-2.5 py-1 text-[10px] font-medium shadow transition-colors ".concat(r===t?"central_manager"===t?"border-[#B58B64] bg-[#B58B64] text-[#FFFEFA]":"border-[#F4F1E9] bg-[#F4F1E9] text-[#19251F]":"border-[#2C3B32] bg-[#19251F]/95 text-[#D9D7CC] hover:border-[#527464]"),children:i},t)})})]})}}}]);