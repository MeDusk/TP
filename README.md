def process_scan(self, data):
        print(f"nouveau scan reçu\n")

        dist_min = min(data.ranges)
        ## Étape 1 : Analyse de Deux Matrices PLS

### Matrice 1 : Progress 

Coefficients d'influence (progressPathCoefs.csv):
```
                achiever   player   socialiser  freeSpirit  disruptor  philanthropist
MIVar           0.215     0.250    -0.154      0.225      -0.531     -0.039
MEVar          -0.356     0.217    -0.220     -0.238       0.449      0.057
amotVar         0.149     0.100     0.032      0.138       0.176     -0.265
```

P-values (progresspVals.csv):
```
                achiever   player   socialiser  freeSpirit  disruptor  philanthropist
MIVar           0.238     0.137     0.395       0.232       0.002***   0.830
MEVar           0.048*    0.185     0.214       0.195       0.008**    0.749
amotVar         0.427     0.559     0.863       0.474       0.306      0.164
```

Interprétation :

L'élément Progression présente des résultats très intéressants, notamment pour le type Disruptor. Les élèves avec un profil Disruptor élevé montrent une influence négative très significative (coef = -0.531, p = 0.002) sur la variation de motivation intrinsèque. Cela signifie que la barre de progression diminue fortement la motivation intrinsèque des Disruptors, ce qui est cohérent avec leur profil : ils cherchent à briser les règles et détestent les systèmes trop structurés.

Paradoxalement, pour ces mêmes Disruptors, l'influence sur la motivation extrinsèque est positive et significative (coef = 0.449, p = 0.008). La progression les motive de manière externe (obtenir une récompense) mais pas de manière interne (plaisir intrinsèque).

Pour les Achievers (accomplisseurs), on observe une influence négative significative sur MEVar (coef = -0.356, p = 0.048). C'est surprenant car on s'attendrait à ce que la progression motive les Achievers. Cela suggère que la simple visualisation de la progression sans récompense tangible peut frustrer ce type de joueur.

Le type Philanthropist montre une influence négative notable sur l'amotivation (coef = -0.265, p = 0.164). Bien que non significative au seuil de 0.05, cette tendance (p < 0.2) suggère que la progression aide à réduire l'amotivation des philanthropes qui aiment aider et progresser collectivement.

### Matrice 2 : Avatar 

Coefficients d'influence (avatarPathCoefs.csv):
```
           MI        ME        amotI
MIVar     -0.188    0.199     0.423
MEVar      0.408    0.207    -0.097
amotVar    0.248    0.209     0.054
```

P-values (avatarpVals.csv):
```
           MI        ME        amotI
MIVar      0.223    0.151     0.005***
MEVar      0.038*   0.231     0.588
amotVar    0.229    0.256     0.776
```

Interprétation :

L'Avatar présente un pattern fascinant concernant l'amotivation initiale. Les élèves avec une amotivation initiale élevée (amotI) montrent une influence positive très significative sur l'amélioration de leur motivation intrinsèque (coef = 0.423, p = 0.005). C'est un résultat crucial : l'avatar est particulièrement efficace pour remotiver les élèves démotivés au départ.

Pour les élèves avec une motivation intrinsèque initiale élevée (MI), on observe une influence positive significative sur la variation de motivation extrinsèque (coef = 0.408, p = 0.038). Les élèves déjà motivés intrinsèquement développent également une motivation externe grâce à l'avatar, créant un effet de double motivation.

Fait intéressan : l'influence de la motivation extrinsèque initiale (ME) n'est significative pour aucune variation de motivation. Cela suggère que l'avatar fonctionne indépendamment du niveau de motivation extrinsèque de départ.

Conclusion : L'avatar est un élément de jeu particulièrement adapté aux élèves initialement démotivés (amotI élevé), ce qui en fait un outil de récupération motivationnelle puissant.

        cmd = Twist()

        if dist_min < 0.5:
            cmd.linear.x = 0
        else:
            cmd.linear.x = 0.15
        self.pub.publish(cmd)


___________________________________________




#!/usr/bin/env python3
import rospy
import math 
from geometry_msgs.msg import Twist
from sensor_msgs.msg import LaserScan







class Escape(object):

    def __init__(self):
        rospy.init_node('escape')
        self.pub = rospy.Publisher("/cmd_vel", Twist, queue_size=10)
        rospy.Subscriber("/scan", LaserScan, self.process_scan)
        

    def process_scan(self, data):
        
        R_front = min(data.ranges[0:10]+data.ranges[350:360])
        R_right = min(data.ranges[260:300])
        R_left = min(data.ranges[60:100])

        cmd = Twist()
        if math.isinf(R_right) and math.isinf(R_left):
            cmd.linear.x = 0.0
            cmd.angular.z=0.0
            self.pub.publish(cmd)
            return
        
        if R_front < 0.7:
            cmd.angular.z=-0.25
            cmd.linear.x=0.0
            self.pub.publish(cmd)
            rospy.sleep(rospy.Duration(0.2))
            return
        elif R_left > 0.5:
            cmd.angular.z=0.05
            cmd.linear.x=0.3
            self.pub.publish(cmd)
            return
        elif R_left < 0.4:
            cmd.angular.z=-0.1
            cmd.linear.x=0.3 
            self.pub.publish(cmd)
            return     
        else :
            cmd.angular.z=0.0
            cmd.linear.x=0.5
            self.pub.publish(cmd)
            return
        
            

    def run(self):
        r = rospy.Rate(5)
        while not rospy.is_shutdown():
            r.sleep()


if __name__ == '__main__':
    node = Escape()
    node.run()







