import { blade, useGeometry } from './geometry.js'

const METAL = { metalness: 0.35, roughness: 0.45 }

// four blades with the generator below
export function Turbine({ shape, rotor }) {
  const hub = shape.radius * 0.17
  const geometry = useGeometry(() => blade(hub * 0.8, shape.bladeRadius), [hub, shape.bladeRadius])
  const housing = shape.radius * 0.7
  const housingY = shape.turbineY - hub * 1.1 - housing / 2
  return (
    <group>
      <group ref={rotor} position-y={shape.turbineY}>
        {[0, 1, 2, 3].map((i) => (
          <mesh key={i} geometry={geometry} rotation-y={(i * Math.PI) / 2 + 0.35}>
            <meshStandardMaterial color="#F0EDE6" roughness={0.4} metalness={0.1} />
          </mesh>
        ))}
        <mesh castShadow>
          <cylinderGeometry args={[hub, hub, hub * 2, 32]} />
          <meshStandardMaterial color="#8A8378" {...METAL} />
        </mesh>
        <mesh position-y={hub} scale={[1, 1.5, 1]}>
          <sphereGeometry args={[hub, 32, 16, 0, Math.PI * 2, 0, Math.PI / 2]} />
          <meshStandardMaterial color="#6B4A32" {...METAL} />
        </mesh>
      </group>
      <mesh position-y={housingY} castShadow>
        <cylinderGeometry args={[hub * 1.25, hub * 1.25, housing, 32]} />
        <meshStandardMaterial color="#5C6468" {...METAL} />
      </mesh>
      <mesh position-y={(housingY - housing / 2) / 2} castShadow>
        <cylinderGeometry args={[hub * 0.45, hub * 0.8, housingY - housing / 2, 24]} />
        <meshStandardMaterial color="#99938A" roughness={0.9} />
      </mesh>
    </group>
  )
}
